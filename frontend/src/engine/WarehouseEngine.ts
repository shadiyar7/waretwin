import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import type {
  AgvRobot,
  CameraPreset,
  Dock,
  Pallet,
  Selection,
  StorageCell,
  Truck,
  VisualMode,
  WarehouseSnapshot,
  WaveWaypoint,
} from '../types/wms'

export interface EngineCallbacks {
  onSelect: (sel: Selection) => void
  onHover?: (label: string | null) => void
  onWebGLFallback?: (reason: string) => void
}

interface PalletAnim {
  id: number
  current: THREE.Vector3
  target: THREE.Vector3
  zone: string
  abc: string
  frozen: boolean
}

interface TruckVisual {
  id: number
  group: THREE.Group
  targetPos: THREE.Vector3
  targetYaw: number
}

interface AgvVisual {
  id: number
  group: THREE.Group
  beaconMat: THREE.MeshStandardMaterial
  targetPos: THREE.Vector3
  status: string
  phaseOffset: number
}

const ZONE_COLOR: Record<string, number> = {
  A: 0x3b82f6,
  B: 0x06b6d4,
  C: 0x10b981,
}

const ABC_COLOR: Record<string, number> = {
  A: 0xef4444,
  B: 0xf59e0b,
  C: 0x0ea5e9,
}

export class WarehouseEngine {
  private container: HTMLElement
  private callbacks: EngineCallbacks
  private scene: THREE.Scene
  private camera: THREE.PerspectiveCamera
  private renderer: THREE.WebGLRenderer
  private controls: OrbitControls
  private resizeObserver: ResizeObserver

  private rootGroup = new THREE.Group()
  private roofGroup = new THREE.Group()
  private heatOverlayGroup = new THREE.Group()
  private tempOverlayGroup = new THREE.Group()
  private tempPadMaterials = new Map<string, { mat: THREE.MeshBasicMaterial; alert: boolean }>()
  private pickRouteGroup = new THREE.Group()
  private highlightGroup = new THREE.Group()
  private highlightRings: THREE.Mesh[] = []
  private roofMaterials: THREE.MeshStandardMaterial[] = []

  // Instanced meshes (single draw call each)
  private palletMesh: THREE.InstancedMesh | null = null
  private palletWoodMesh: THREE.InstancedMesh | null = null
  private palletIds: number[] = []
  private palletAnims = new Map<number, PalletAnim>()

  private freeCellMesh: THREE.InstancedMesh | null = null
  private freeCellIds: number[] = []

  private dockHitMeshes = new Map<number, THREE.Mesh>()
  private dockLampMaterials = new Map<number, THREE.MeshStandardMaterial>()
  private truckVisuals = new Map<number, TruckVisual>()
  private agvVisuals = new Map<number, AgvVisual>()

  private snapshot: WarehouseSnapshot | null = null
  private selection: Selection = null
  private visualMode: VisualMode = 'zones'
  private pickRouteCellCode: string | null = null
  private multiStopWaypoints: WaveWaypoint[] = []
  private multiStopCells: string[] = []
  private highlightedCellCodes: string[] = []
  private roofCutaway = false
  private cutawayProgress = 0
  private layoutBuiltForWarehouseId: number | null = null
  private layoutCellCount = 0

  private raycaster = new THREE.Raycaster()
  private pointer = new THREE.Vector2()
  private downPos = { x: 0, y: 0 }

  private rafId: number | null = null
  private lastTime = performance.now()
  private elapsed = 0
  private disposed = false
  private paused = false

  private readonly defaultPos = new THREE.Vector3(52, 42, 54)
  private readonly defaultTarget = new THREE.Vector3(0, 2, 4)

  private flyTargetCam: THREE.Vector3 | null = null
  private flyTargetLook: THREE.Vector3 | null = null

  private readonly tempObj = new THREE.Object3D()
  private readonly tempColor = new THREE.Color()

  constructor(container: HTMLElement, callbacks: EngineCallbacks) {
    this.container = container
    this.callbacks = callbacks

    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color(0xdce8f8)
    this.scene.fog = new THREE.Fog(0xdce8f8, 120, 260)

    const w = container.clientWidth || window.innerWidth
    const h = container.clientHeight || window.innerHeight
    this.camera = new THREE.PerspectiveCamera(32, w / h, 0.5, 450)
    this.camera.position.copy(this.defaultPos)

    try {
      this.renderer = new THREE.WebGLRenderer({
        antialias: true,
        powerPreference: 'high-performance',
        preserveDrawingBuffer: false,
      })
    } catch {
      throw new Error('WebGL недоступен в текущем браузере')
    }

    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    this.renderer.setSize(w, h)
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 1.08
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    this.renderer.domElement.style.display = 'block'
    this.renderer.domElement.style.width = '100%'
    this.renderer.domElement.style.height = '100%'
    this.renderer.domElement.style.outline = 'none'
    container.appendChild(this.renderer.domElement)

    this.controls = new OrbitControls(this.camera, this.renderer.domElement)
    this.controls.enableDamping = true
    this.controls.dampingFactor = 0.08
    this.controls.screenSpacePanning = false
    this.controls.minDistance = 16
    this.controls.maxDistance = 140
    this.controls.minPolarAngle = 0.15
    this.controls.maxPolarAngle = 1.26
    this.controls.target.copy(this.defaultTarget)
    this.controls.update()

    this.setupLights()
    this.scene.add(this.rootGroup)

    this.resizeObserver = new ResizeObserver(this.handleResize)
    this.resizeObserver.observe(container)

    const dom = this.renderer.domElement
    dom.addEventListener('pointerdown', this.onPointerDown)
    dom.addEventListener('pointerup', this.onPointerUp)
    dom.addEventListener('pointermove', this.onPointerMove)
    dom.addEventListener('webglcontextlost', this.onContextLost)
    document.addEventListener('visibilitychange', this.onVisibilityChange)

    this.startLoop()
  }

  private setupLights(): void {
    const hemi = new THREE.HemisphereLight(0xf4f8ff, 0xcad6ea, 1.25)
    this.scene.add(hemi)

    const sun = new THREE.DirectionalLight(0xffffff, 2.2)
    sun.position.set(-48, 72, 42)
    sun.castShadow = true
    sun.shadow.mapSize.set(2048, 2048)
    sun.shadow.bias = -0.0004
    sun.shadow.normalBias = 0.04
    sun.shadow.camera.left = -45
    sun.shadow.camera.right = 45
    sun.shadow.camera.top = 45
    sun.shadow.camera.bottom = -45
    sun.shadow.camera.near = 10
    sun.shadow.camera.far = 170
    this.scene.add(sun)

    const fill = new THREE.DirectionalLight(0xdbeafe, 0.45)
    fill.position.set(45, 30, -35)
    this.scene.add(fill)
  }

  public syncSnapshot(snap: WarehouseSnapshot): void {
    if (this.disposed) return
    this.snapshot = snap

    if (
      this.layoutBuiltForWarehouseId !== snap.warehouse.id ||
      this.layoutCellCount !== snap.cells.length
    ) {
      this.buildStaticWarehouse(snap)
      this.layoutBuiltForWarehouseId = snap.warehouse.id
      this.layoutCellCount = snap.cells.length
    }

    this.syncDocks(snap.docks)
    this.syncPallets(snap.pallets, snap.cells)
    this.syncFreeCells(snap.cells)
    this.syncTrucks(snap.trucks, snap.docks)
    this.syncAgvs(snap.agvs ?? [])
    this.refreshTempOverlay()
    this.rebuildPickRoute()
    this.rebuildHighlightRings()
  }

  public setSelection(sel: Selection): void {
    this.selection = sel
    this.refreshPalletColors()
    this.refreshFreeCellColors()
  }

  public setVisualMode(mode: VisualMode): void {
    this.visualMode = mode
    this.heatOverlayGroup.visible = mode === 'heatmap'
    this.tempOverlayGroup.visible = mode === 'temperature'
    this.refreshTempOverlay()
    this.refreshPalletColors()
  }

  public setPickRoute(cellCode: string | null): void {
    this.pickRouteCellCode = cellCode
    if (cellCode) {
      this.multiStopWaypoints = []
      this.multiStopCells = []
    }
    this.rebuildPickRoute()
    if (cellCode && this.snapshot) {
      const cell = this.snapshot.cells.find((c) => c.code === cellCode)
      if (cell) {
        this.focusPoint(cell.x, cell.y, cell.z)
      }
    }
  }

  public setMultiStopRoute(waypoints: WaveWaypoint[], stopCells: string[]): void {
    this.multiStopWaypoints = waypoints
    this.multiStopCells = stopCells
    if (waypoints.length > 0) {
      this.pickRouteCellCode = null
      this.setCameraPreset('top')
    }
    this.rebuildPickRoute()
  }

  public setHighlightedCells(cellCodes: string[]): void {
    this.highlightedCellCodes = cellCodes
    this.rebuildHighlightRings()
    if (cellCodes.length > 0 && this.snapshot) {
      const first = this.snapshot.cells.find((c) => c.code === cellCodes[0])
      if (first) this.focusPoint(first.x, first.y, first.z)
    }
  }

  public setRoofCutaway(enabled: boolean): void {
    this.roofCutaway = enabled
    if (this.freeCellMesh) {
      this.freeCellMesh.visible = enabled
    }
  }

  public setCameraPreset(preset: CameraPreset): void {
    switch (preset) {
      case 'iso':
        this.flyTargetCam = this.defaultPos.clone()
        this.flyTargetLook = this.defaultTarget.clone()
        break
      case 'top':
        this.flyTargetCam = new THREE.Vector3(0, 72, 6)
        this.flyTargetLook = new THREE.Vector3(0, 0, 2)
        break
      case 'docks':
        this.flyTargetCam = new THREE.Vector3(24, 18, 44)
        this.flyTargetLook = new THREE.Vector3(0, 2, 18)
        break
      case 'aisle':
        this.flyTargetCam = new THREE.Vector3(-8, 16, 22)
        this.flyTargetLook = new THREE.Vector3(-2, 2.5, -3)
        break
    }
  }

  public resetView(): void {
    this.setCameraPreset('iso')
  }

  public zoomStep(factor: number): void {
    const offset = this.camera.position.clone().sub(this.controls.target)
    offset.multiplyScalar(factor)
    const len = offset.length()
    if (len < 16 || len > 135) return
    this.camera.position.copy(this.controls.target).add(offset)
    this.controls.update()
  }

  public rotateStep(dir: -1 | 1): void {
    const offset = this.camera.position.clone().sub(this.controls.target)
    offset.applyAxisAngle(new THREE.Vector3(0, 1, 0), (dir * Math.PI) / 4)
    this.camera.position.copy(this.controls.target).add(offset)
    this.controls.update()
  }

  public focusPoint(x: number, y: number, z: number): void {
    this.flyTargetLook = new THREE.Vector3(x, y, z)
    this.flyTargetCam = new THREE.Vector3(x + 24, y + 20, z + 26)
  }

  private buildStaticWarehouse(snap: WarehouseSnapshot): void {
    const { width_m: W, depth_m: D, height_m: H } = snap.warehouse

    while (this.rootGroup.children.length > 0) {
      const child = this.rootGroup.children[0]
      this.rootGroup.remove(child)
    }
    this.roofGroup = new THREE.Group()
    this.heatOverlayGroup = new THREE.Group()
    this.tempOverlayGroup = new THREE.Group()
    this.tempPadMaterials.clear()
    this.pickRouteGroup = new THREE.Group()
    this.highlightGroup = new THREE.Group()
    this.highlightRings = []
    this.roofMaterials = []
    this.dockHitMeshes.clear()
    this.dockLampMaterials.clear()
    this.truckVisuals.clear()
    this.agvVisuals.clear()
    this.palletAnims.clear()

    // Ground lawn
    const grass = new THREE.Mesh(
      new THREE.PlaneGeometry(240, 240),
      new THREE.MeshStandardMaterial({ color: 0xd3e4d2, roughness: 0.98 }),
    )
    grass.rotation.x = -Math.PI / 2
    grass.position.y = -0.08
    grass.receiveShadow = true
    this.rootGroup.add(grass)

    // Concrete yard apron
    const yard = new THREE.Mesh(
      new THREE.BoxGeometry(W + 16, 0.16, D + 30),
      new THREE.MeshStandardMaterial({ color: 0xe7edf5, roughness: 0.9 }),
    )
    yard.position.set(0, -0.02, 11)
    yard.receiveShadow = true
    this.rootGroup.add(yard)

    // Road strip
    const road = new THREE.Mesh(
      new THREE.BoxGeometry(160, 0.06, 9),
      new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.85 }),
    )
    road.position.set(0, 0.03, 35)
    road.receiveShadow = true
    this.rootGroup.add(road)

    // Dashed road markings
    const dashGeo = new THREE.BoxGeometry(3.2, 0.02, 0.28)
    const dashMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc })
    const dashMesh = new THREE.InstancedMesh(dashGeo, dashMat, 18)
    for (let i = 0; i < 18; i++) {
      this.tempObj.position.set(-68 + i * 8, 0.07, 35)
      this.tempObj.rotation.set(0, 0, 0)
      this.tempObj.scale.set(1, 1, 1)
      this.tempObj.updateMatrix()
      dashMesh.setMatrixAt(i, this.tempObj.matrix)
    }
    this.rootGroup.add(dashMesh)

    // Floor slab
    const floor = new THREE.Mesh(
      new THREE.BoxGeometry(W, 0.2, D),
      new THREE.MeshStandardMaterial({ color: 0xdbe3ee, roughness: 0.82 }),
    )
    floor.position.set(0, 0.08, 0)
    floor.receiveShadow = true
    this.rootGroup.add(floor)

    // Heatmap zone pads (visible in 'heatmap' mode)
    const zonePads: Array<{ x: number; color: number }> = [
      { x: -14.2, color: 0xef4444 },
      { x: 0.0, color: 0xf59e0b },
      { x: 14.2, color: 0x0ea5e9 },
    ]
    for (const zp of zonePads) {
      const pad = new THREE.Mesh(
        new THREE.PlaneGeometry(10.5, 24),
        new THREE.MeshBasicMaterial({
          color: zp.color,
          transparent: true,
          opacity: 0.16,
          depthWrite: false,
        }),
      )
      pad.rotation.x = -Math.PI / 2
      pad.position.set(zp.x, 0.2, -2)
      this.heatOverlayGroup.add(pad)
    }
    this.heatOverlayGroup.visible = this.visualMode === 'heatmap'
    this.rootGroup.add(this.heatOverlayGroup)

    // IoT temperature zone pads (visible in 'temperature' mode)
    const tempZoneDefs: Array<{ code: string; x: number; baseColor: number }> = [
      { code: 'A', x: -14.2, baseColor: 0x10b981 },
      { code: 'B', x: 0.0, baseColor: 0x06b6d4 },
      { code: 'C', x: 14.2, baseColor: 0x3b82f6 },
    ]
    for (const tz of tempZoneDefs) {
      const mat = new THREE.MeshBasicMaterial({
        color: tz.baseColor,
        transparent: true,
        opacity: 0.28,
        depthWrite: false,
      })
      const pad = new THREE.Mesh(new THREE.PlaneGeometry(11.0, 24.5), mat)
      pad.rotation.x = -Math.PI / 2
      pad.position.set(tz.x, 0.22, -2)
      this.tempOverlayGroup.add(pad)
      this.tempPadMaterials.set(tz.code, { mat, alert: false })
    }
    this.tempOverlayGroup.visible = this.visualMode === 'temperature'
    this.rootGroup.add(this.tempOverlayGroup)

    this.rootGroup.add(this.pickRouteGroup)
    this.rootGroup.add(this.highlightGroup)

    // Lower plinth walls
    const plinthMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.8 })
    const backPlinth = new THREE.Mesh(new THREE.BoxGeometry(W, 1.4, 0.4), plinthMat)
    backPlinth.position.set(0, 0.7, -D / 2)
    backPlinth.castShadow = true
    backPlinth.receiveShadow = true
    this.rootGroup.add(backPlinth)

    for (const side of [-1, 1]) {
      const sidePlinth = new THREE.Mesh(new THREE.BoxGeometry(0.4, 1.4, D), plinthMat)
      sidePlinth.position.set(side * (W / 2), 0.7, 0)
      sidePlinth.castShadow = true
      sidePlinth.receiveShadow = true
      this.rootGroup.add(sidePlinth)
    }

    // Upper shell + roof
    const makeShellMat = (color: number, roughness = 0.75) => {
      const mat = new THREE.MeshStandardMaterial({
        color,
        roughness,
        transparent: true,
        opacity: 1,
      })
      this.roofMaterials.push(mat)
      return mat
    }

    const wallMat = makeShellMat(0xf8fafc, 0.82)
    const fasciaMat = makeShellMat(0x2563eb, 0.45)
    const roofMat = makeShellMat(0xe2e8f0, 0.92)
    const acMat = makeShellMat(0x94a3b8, 0.6)

    const backWall = new THREE.Mesh(new THREE.BoxGeometry(W, H - 1.4, 0.35), wallMat)
    backWall.position.set(0, 1.4 + (H - 1.4) / 2, -D / 2)
    backWall.castShadow = true
    this.roofGroup.add(backWall)

    for (const side of [-1, 1]) {
      const sideWall = new THREE.Mesh(new THREE.BoxGeometry(0.35, H - 1.4, D), wallMat)
      sideWall.position.set(side * (W / 2), 1.4 + (H - 1.4) / 2, 0)
      sideWall.castShadow = true
      this.roofGroup.add(sideWall)
    }

    const frontHeader = new THREE.Mesh(new THREE.BoxGeometry(W, H - 4.8, 0.35), wallMat)
    frontHeader.position.set(0, 4.8 + (H - 4.8) / 2, D / 2)
    frontHeader.castShadow = true
    this.roofGroup.add(frontHeader)

    const fascia = new THREE.Mesh(new THREE.BoxGeometry(W + 0.4, 1.0, D + 0.4), fasciaMat)
    fascia.position.set(0, H - 0.5, 0)
    this.roofGroup.add(fascia)

    const roof = new THREE.Mesh(new THREE.BoxGeometry(W + 0.3, 0.35, D + 0.3), roofMat)
    roof.position.set(0, H + 0.15, 0)
    roof.castShadow = true
    roof.receiveShadow = true
    this.roofGroup.add(roof)

    for (const rx of [-12, 0, 12]) {
      const ac = new THREE.Mesh(new THREE.BoxGeometry(4.2, 1.2, 2.4), acMat)
      ac.position.set(rx, H + 0.9, -4)
      ac.castShadow = true
      this.roofGroup.add(ac)
    }

    this.rootGroup.add(this.roofGroup)
    this.buildRacksInstanced(snap.cells)
    this.buildDockStructures(snap.docks)

    const maxPallets = Math.max(snap.cells.length + 24, 120)
    const cargoGeo = new THREE.BoxGeometry(1.45, 1.1, 1.45)
    const cargoMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.55 })
    this.palletMesh = new THREE.InstancedMesh(cargoGeo, cargoMat, maxPallets)
    this.palletMesh.castShadow = true
    this.palletMesh.receiveShadow = true
    this.palletMesh.count = 0
    this.rootGroup.add(this.palletMesh)

    const woodGeo = new THREE.BoxGeometry(1.55, 0.18, 1.55)
    const woodMat = new THREE.MeshStandardMaterial({ color: 0xd9a05b, roughness: 0.9 })
    this.palletWoodMesh = new THREE.InstancedMesh(woodGeo, woodMat, maxPallets)
    this.palletWoodMesh.castShadow = true
    this.palletWoodMesh.count = 0
    this.rootGroup.add(this.palletWoodMesh)

    const cellGeo = new THREE.BoxGeometry(1.4, 0.14, 1.4)
    const cellMat = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.55,
      roughness: 0.4,
    })
    this.freeCellMesh = new THREE.InstancedMesh(cellGeo, cellMat, Math.max(snap.cells.length, 1))
    this.freeCellMesh.count = 0
    this.freeCellMesh.visible = this.roofCutaway
    this.rootGroup.add(this.freeCellMesh)
  }

  private buildRacksInstanced(cells: StorageCell[]): void {
    const bays = new Map<string, { x: number; z: number }>()
    for (const c of cells) {
      bays.set(`${c.zone}-${c.aisle}-${c.bay}`, { x: c.x, z: c.z })
    }
    const bayList = [...bays.values()]
    if (bayList.length === 0) return

    const postGeo = new THREE.BoxGeometry(0.14, 7.6, 0.14)
    const postMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.6 })
    const posts = new THREE.InstancedMesh(postGeo, postMat, bayList.length * 4)
    posts.castShadow = true

    const beamGeo = new THREE.BoxGeometry(2.1, 0.12, 2.0)
    const beamMat = new THREE.MeshStandardMaterial({ color: 0x3b82f6, roughness: 0.5 })
    const beams = new THREE.InstancedMesh(beamGeo, beamMat, bayList.length * 3)

    let pIdx = 0
    let bIdx = 0
    const corners: [number, number][] = [
      [-1.0, -0.95],
      [1.0, -0.95],
      [-1.0, 0.95],
      [1.0, 0.95],
    ]
    const shelfYs = [0.22, 2.72, 5.22]

    for (const b of bayList) {
      for (const [ox, oz] of corners) {
        this.tempObj.position.set(b.x + ox, 3.9, b.z + oz)
        this.tempObj.rotation.set(0, 0, 0)
        this.tempObj.scale.set(1, 1, 1)
        this.tempObj.updateMatrix()
        posts.setMatrixAt(pIdx++, this.tempObj.matrix)
      }
      for (const sy of shelfYs) {
        this.tempObj.position.set(b.x, sy, b.z)
        this.tempObj.rotation.set(0, 0, 0)
        this.tempObj.scale.set(1, 1, 1)
        this.tempObj.updateMatrix()
        beams.setMatrixAt(bIdx++, this.tempObj.matrix)
      }
    }
    posts.instanceMatrix.needsUpdate = true
    beams.instanceMatrix.needsUpdate = true
    this.rootGroup.add(posts, beams)
  }

  private buildDockStructures(docks: Dock[]): void {
    const frameMat = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.7 })
    const doorMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.6 })
    const apronMarkMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.8 })

    for (const dock of docks) {
      const g = new THREE.Group()
      g.position.set(dock.x, 0, dock.z)

      const shelter = new THREE.Mesh(new THREE.BoxGeometry(4.2, 4.4, 0.8), frameMat)
      shelter.position.set(0, 2.2, 0.2)
      shelter.castShadow = true
      g.add(shelter)

      const door = new THREE.Mesh(new THREE.BoxGeometry(3.2, 3.6, 0.15), doorMat)
      door.position.set(0, 1.9, 0.56)
      g.add(door)

      const lampMat = new THREE.MeshStandardMaterial({
        color: 0x22c55e,
        emissive: 0x22c55e,
        emissiveIntensity: 1.4,
      })
      this.dockLampMaterials.set(dock.id, lampMat)
      const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.28, 12, 12), lampMat)
      lamp.position.set(1.5, 4.65, 0.45)
      g.add(lamp)

      for (const sx of [-1.8, 1.8]) {
        const stripe = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.04, 11), apronMarkMat)
        stripe.position.set(sx, 0.08, 6.2)
        g.add(stripe)
      }

      const hitMesh = new THREE.Mesh(
        new THREE.BoxGeometry(4.8, 4.8, 4.0),
        new THREE.MeshBasicMaterial({ visible: false }),
      )
      hitMesh.position.set(0, 2.4, 1.5)
      hitMesh.userData = { kind: 'dock', id: dock.id, label: `Док ${dock.code}` }
      g.add(hitMesh)
      this.dockHitMeshes.set(dock.id, hitMesh)

      this.rootGroup.add(g)
    }
  }

  private rebuildPickRoute(): void {
    while (this.pickRouteGroup.children.length > 0) {
      const c = this.pickRouteGroup.children[0]
      this.pickRouteGroup.remove(c)
      this.disposeObject3D(c)
    }
    if (!this.snapshot) return

    if (this.multiStopWaypoints.length >= 2) {
      const pts = this.multiStopWaypoints.map((w) => new THREE.Vector3(w.x, w.y, w.z))
      // Deduplicate consecutive identical points so CatmullRomCurve3 stays well-conditioned
      const cleanPts: THREE.Vector3[] = []
      for (const p of pts) {
        if (cleanPts.length === 0 || cleanPts[cleanPts.length - 1].distanceToSquared(p) > 0.01) {
          cleanPts.push(p)
        }
      }
      if (cleanPts.length >= 2) {
        const curve = new THREE.CatmullRomCurve3(cleanPts, false, 'catmullrom', 0.12)
        const tube = new THREE.Mesh(
          new THREE.TubeGeometry(curve, Math.min(220, cleanPts.length * 10), 0.24, 10, false),
          new THREE.MeshStandardMaterial({
            color: 0x06b6d4,
            emissive: 0x06b6d4,
            emissiveIntensity: 1.45,
          }),
        )
        this.pickRouteGroup.add(tube)
      }

      const cellMap = new Map(this.snapshot.cells.map((c) => [c.code, c]))
      this.multiStopCells.forEach((code, idx) => {
        const cell = cellMap.get(code)
        if (!cell) return
        const ring = new THREE.Mesh(
          new THREE.RingGeometry(1.05, 1.55, 24),
          new THREE.MeshBasicMaterial({
            color: idx === 0 ? 0x10b981 : 0x06b6d4,
            side: THREE.DoubleSide,
          }),
        )
        ring.rotation.x = -Math.PI / 2
        ring.position.set(cell.x, cell.y + 1.18, cell.z)
        this.pickRouteGroup.add(ring)

        const pin = new THREE.Mesh(
          new THREE.SphereGeometry(0.42, 12, 12),
          new THREE.MeshStandardMaterial({
            color: idx === 0 ? 0x10b981 : 0x0284c7,
            emissive: idx === 0 ? 0x10b981 : 0x0284c7,
            emissiveIntensity: 1.2,
          }),
        )
        pin.position.set(cell.x, cell.y + 1.85, cell.z)
        this.pickRouteGroup.add(pin)
      })
      return
    }

    if (!this.pickRouteCellCode) return
    const cell = this.snapshot.cells.find((c) => c.code === this.pickRouteCellCode)
    if (!cell) return

    const corridorX = cell.x < 0 ? -7.2 : 7.2
    const pts = [
      new THREE.Vector3(-3.5, 0.38, 13.5),
      new THREE.Vector3(corridorX, 0.38, 12.2),
      new THREE.Vector3(corridorX, 0.38, cell.z),
      new THREE.Vector3(cell.x, 0.38, cell.z),
      new THREE.Vector3(cell.x, Math.max(0.5, cell.y + 0.4), cell.z),
    ]
    const curve = new THREE.CatmullRomCurve3(pts, false, 'catmullrom', 0.15)
    const tube = new THREE.Mesh(
      new THREE.TubeGeometry(curve, 48, 0.22, 10, false),
      new THREE.MeshStandardMaterial({
        color: 0x10b981,
        emissive: 0x10b981,
        emissiveIntensity: 1.5,
      }),
    )
    this.pickRouteGroup.add(tube)

    const ring = new THREE.Mesh(
      new THREE.RingGeometry(1.1, 1.55, 24),
      new THREE.MeshBasicMaterial({ color: 0x10b981, side: THREE.DoubleSide }),
    )
    ring.rotation.x = -Math.PI / 2
    ring.position.set(cell.x, cell.y + 1.15, cell.z)
    this.pickRouteGroup.add(ring)
  }

  private rebuildHighlightRings(): void {
    while (this.highlightGroup.children.length > 0) {
      const c = this.highlightGroup.children[0]
      this.highlightGroup.remove(c)
      this.disposeObject3D(c)
    }
    this.highlightRings = []
    if (!this.snapshot || this.highlightedCellCodes.length === 0) return

    const cellMap = new Map(this.snapshot.cells.map((c) => [c.code, c]))
    for (const code of this.highlightedCellCodes) {
      const cell = cellMap.get(code)
      if (!cell) continue
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(1.15, 1.65, 28),
        new THREE.MeshBasicMaterial({
          color: 0xf59e0b,
          transparent: true,
          opacity: 0.9,
          side: THREE.DoubleSide,
        }),
      )
      ring.rotation.x = -Math.PI / 2
      ring.position.set(cell.x, cell.y + 1.25, cell.z)
      this.highlightGroup.add(ring)
      this.highlightRings.push(ring)
    }
  }

  private syncDocks(docks: Dock[]): void {
    for (const d of docks) {
      const mat = this.dockLampMaterials.get(d.id)
      if (!mat) continue
      const color = d.status === 'free' ? 0x22c55e : d.status === 'occupied' ? 0x3b82f6 : 0xef4444
      mat.color.setHex(color)
      mat.emissive.setHex(color)
    }
  }

  private syncPallets(pallets: Pallet[], cells: StorageCell[]): void {
    if (!this.palletMesh || !this.palletWoodMesh) return
    const cellMap = new Map(cells.map((c) => [c.id, c]))
    const activeIds = new Set<number>()
    this.palletIds = []

    pallets.forEach((p, idx) => {
      const cell = p.cell_id !== null ? cellMap.get(p.cell_id) : undefined
      const tx = cell ? cell.x : -18 + (idx % 6) * 2.2
      const ty = cell ? cell.y : 0.35
      const tz = cell ? cell.z : 12.5
      const zone = cell?.zone ?? 'A'

      activeIds.add(p.id)
      this.palletIds.push(p.id)

      const existing = this.palletAnims.get(p.id)
      if (existing) {
        existing.target.set(tx, ty, tz)
        existing.zone = zone
        existing.abc = p.abc_class
        existing.frozen = p.frozen
      } else {
        this.palletAnims.set(p.id, {
          id: p.id,
          current: new THREE.Vector3(tx, ty, tz),
          target: new THREE.Vector3(tx, ty, tz),
          zone,
          abc: p.abc_class,
          frozen: p.frozen,
        })
      }
    })

    for (const id of [...this.palletAnims.keys()]) {
      if (!activeIds.has(id)) this.palletAnims.delete(id)
    }

    this.palletMesh.count = this.palletIds.length
    this.palletWoodMesh.count = this.palletIds.length
    this.updatePalletMatrices(1)
    this.refreshPalletColors()
  }

  private refreshTempOverlay(): void {
    const sensors = this.snapshot?.sensors ?? []
    const byZone = new Map(sensors.map((s) => [s.zone_code, s]))
    const defaults: Record<string, number> = { A: 0x10b981, B: 0x06b6d4, C: 0x3b82f6 }
    for (const [zoneCode, entry] of this.tempPadMaterials.entries()) {
      const s = byZone.get(zoneCode)
      if (s?.status === 'alert') {
        entry.mat.color.setHex(0xe11d48)
        entry.alert = true
      } else if (s?.status === 'warning') {
        entry.mat.color.setHex(0xf59e0b)
        entry.alert = false
        entry.mat.opacity = 0.34
      } else {
        entry.mat.color.setHex(defaults[zoneCode] ?? 0x10b981)
        entry.alert = false
        entry.mat.opacity = 0.24
      }
    }
    if (this.visualMode === 'temperature') this.refreshPalletColors()
  }

  private refreshPalletColors(): void {
    if (!this.palletMesh) return
    const sensorByZone = new Map((this.snapshot?.sensors ?? []).map((s) => [s.zone_code, s]))
    this.palletIds.forEach((id, idx) => {
      const anim = this.palletAnims.get(id)
      const isSelected = this.selection?.kind === 'pallet' && this.selection.id === id
      let hex = 0x3b82f6
      if (isSelected) {
        hex = 0xf59e0b
      } else if (this.visualMode === 'heatmap') {
        hex = ABC_COLOR[anim?.abc ?? 'B'] ?? 0xf59e0b
      } else if (this.visualMode === 'frozen') {
        hex = anim?.frozen ? 0xe11d48 : 0xcbd5e1
      } else if (this.visualMode === 'temperature') {
        const s = sensorByZone.get(anim?.zone ?? 'A')
        if (s?.status === 'alert') hex = 0xe11d48
        else if (s?.status === 'warning') hex = 0xf59e0b
        else if (anim?.zone === 'C') hex = 0x3b82f6
        else if (anim?.zone === 'B') hex = 0x06b6d4
        else hex = 0x10b981
      } else {
        hex = anim?.frozen ? 0x9333ea : (ZONE_COLOR[anim?.zone ?? 'A'] ?? 0x3b82f6)
      }
      this.tempColor.setHex(hex)
      this.palletMesh!.setColorAt(idx, this.tempColor)
    })
    if (this.palletMesh.instanceColor) this.palletMesh.instanceColor.needsUpdate = true
  }

  private updatePalletMatrices(lerpFactor: number): void {
    if (!this.palletMesh || !this.palletWoodMesh) return
    let changed = false
    this.palletIds.forEach((id, idx) => {
      const anim = this.palletAnims.get(id)
      if (!anim) return
      if (lerpFactor >= 1) {
        anim.current.copy(anim.target)
        changed = true
      } else if (anim.current.distanceToSquared(anim.target) > 0.0001) {
        anim.current.lerp(anim.target, lerpFactor)
        changed = true
      }

      this.tempObj.position.set(anim.current.x, anim.current.y - 0.14, anim.current.z)
      this.tempObj.rotation.set(0, 0, 0)
      this.tempObj.scale.set(1, 1, 1)
      this.tempObj.updateMatrix()
      this.palletWoodMesh!.setMatrixAt(idx, this.tempObj.matrix)

      this.tempObj.position.set(anim.current.x, anim.current.y + 0.5, anim.current.z)
      this.tempObj.updateMatrix()
      this.palletMesh!.setMatrixAt(idx, this.tempObj.matrix)
    })
    if (changed) {
      this.palletWoodMesh.instanceMatrix.needsUpdate = true
      this.palletMesh.instanceMatrix.needsUpdate = true
    }
  }

  private syncFreeCells(cells: StorageCell[]): void {
    if (!this.freeCellMesh) return
    const free = cells.filter((c) => !c.occupied)
    this.freeCellIds = free.map((c) => c.id)
    this.freeCellMesh.count = free.length

    free.forEach((c, idx) => {
      this.tempObj.position.set(c.x, c.y - 0.12, c.z)
      this.tempObj.rotation.set(0, 0, 0)
      this.tempObj.scale.set(1, 1, 1)
      this.tempObj.updateMatrix()
      this.freeCellMesh!.setMatrixAt(idx, this.tempObj.matrix)
    })
    this.freeCellMesh.instanceMatrix.needsUpdate = true
    this.refreshFreeCellColors()
  }

  private refreshFreeCellColors(): void {
    if (!this.freeCellMesh) return
    this.freeCellIds.forEach((id, idx) => {
      const selected = this.selection?.kind === 'cell' && this.selection.id === id
      this.tempColor.setHex(selected ? 0xf59e0b : 0x22c55e)
      this.freeCellMesh!.setColorAt(idx, this.tempColor)
    })
    if (this.freeCellMesh.instanceColor) this.freeCellMesh.instanceColor.needsUpdate = true
  }

  private syncAgvs(agvs: AgvRobot[]): void {
    const activeIds = new Set<number>()
    for (const a of agvs) {
      activeIds.add(a.id)
      const existing = this.agvVisuals.get(a.id)
      if (!existing) {
        const { group, beaconMat } = this.createAgvMesh(a)
        group.position.set(a.x, 0.22, a.z)
        this.rootGroup.add(group)
        this.agvVisuals.set(a.id, {
          id: a.id,
          group,
          beaconMat,
          targetPos: new THREE.Vector3(a.target_x, 0.22, a.target_z),
          status: a.status,
          phaseOffset: a.id * 1.4,
        })
      } else {
        existing.targetPos.set(a.target_x, 0.22, a.target_z)
        existing.status = a.status
        const hex = a.status === 'carrying' ? 0x06b6d4 : a.status === 'charging' ? 0xf59e0b : 0x22c55e
        existing.beaconMat.color.setHex(hex)
        existing.beaconMat.emissive.setHex(hex)
      }
    }

    for (const [id, vis] of this.agvVisuals.entries()) {
      if (!activeIds.has(id)) {
        this.rootGroup.remove(vis.group)
        this.disposeObject3D(vis.group)
        this.agvVisuals.delete(id)
      }
    }
  }

  private createAgvMesh(agv: AgvRobot): { group: THREE.Group; beaconMat: THREE.MeshStandardMaterial } {
    const g = new THREE.Group()

    const body = new THREE.Mesh(
      new THREE.BoxGeometry(1.35, 0.34, 1.7),
      new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.4 }),
    )
    body.position.y = 0.22
    body.castShadow = true
    g.add(body)

    const deck = new THREE.Mesh(
      new THREE.BoxGeometry(1.15, 0.08, 1.3),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 }),
    )
    deck.position.y = 0.43
    g.add(deck)

    const hex = agv.status === 'carrying' ? 0x06b6d4 : agv.status === 'charging' ? 0xf59e0b : 0x22c55e
    const beaconMat = new THREE.MeshStandardMaterial({
      color: hex,
      emissive: hex,
      emissiveIntensity: 1.6,
    })
    const beacon = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.22, 12), beaconMat)
    beacon.position.set(0, 0.56, 0.58)
    g.add(beacon)

    const hit = new THREE.Mesh(
      new THREE.BoxGeometry(2.0, 1.5, 2.2),
      new THREE.MeshBasicMaterial({ visible: false }),
    )
    hit.position.y = 0.7
    hit.userData = { kind: 'agv', id: agv.id, label: `Робот ${agv.code} (${agv.battery_pct}%)` }
    g.add(hit)

    return { group: g, beaconMat }
  }

  private syncTrucks(trucks: Truck[], docks: Dock[]): void {
    const dockMap = new Map(docks.map((d) => [d.id, d]))
    const activeIds = new Set<number>()
    let enRouteIdx = 0

    for (const t of trucks) {
      if (t.status === 'departed') continue
      activeIds.add(t.id)

      let tx = -24 + enRouteIdx * 13
      let tz = 35
      let yaw = Math.PI / 2

      if (t.dock_id !== null) {
        const dock = dockMap.get(t.dock_id)
        if (dock) {
          tx = dock.x
          tz = dock.z + 5.8
          yaw = 0
        }
      } else {
        enRouteIdx++
      }

      let vis = this.truckVisuals.get(t.id)
      if (!vis) {
        const group = this.createTruckMesh(t)
        group.position.set(tx, 0, tz)
        group.rotation.y = yaw
        this.rootGroup.add(group)
        vis = {
          id: t.id,
          group,
          targetPos: new THREE.Vector3(tx, 0, tz),
          targetYaw: yaw,
        }
        this.truckVisuals.set(t.id, vis)
      } else {
        vis.targetPos.set(tx, 0, tz)
        vis.targetYaw = yaw
      }
    }

    for (const [id, vis] of this.truckVisuals.entries()) {
      if (!activeIds.has(id)) {
        this.rootGroup.remove(vis.group)
        this.disposeObject3D(vis.group)
        this.truckVisuals.delete(id)
      }
    }
  }

  private createTruckMesh(truck: Truck): THREE.Group {
    const g = new THREE.Group()

    const trailer = new THREE.Mesh(
      new THREE.BoxGeometry(2.5, 2.7, 7.6),
      new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.55 }),
    )
    trailer.position.set(0, 1.85, -1.2)
    trailer.castShadow = true
    trailer.receiveShadow = true
    g.add(trailer)

    const stripe = new THREE.Mesh(
      new THREE.BoxGeometry(2.54, 0.35, 7.1),
      new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.45 }),
    )
    stripe.position.set(0, 1.35, -1.2)
    g.add(stripe)

    const cab = new THREE.Mesh(
      new THREE.BoxGeometry(2.45, 2.35, 2.4),
      new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.45 }),
    )
    cab.position.set(0, 1.65, 3.9)
    cab.castShadow = true
    g.add(cab)

    const windshield = new THREE.Mesh(
      new THREE.BoxGeometry(2.1, 0.85, 0.08),
      new THREE.MeshStandardMaterial({ color: 0x38bdf8, roughness: 0.2 }),
    )
    windshield.position.set(0, 2.1, 5.1)
    g.add(windshield)

    const wheelGeo = new THREE.CylinderGeometry(0.46, 0.46, 0.35, 12)
    const wheelMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.9 })
    for (const wz of [-4.0, -2.6, 3.8]) {
      for (const wx of [-1.15, 1.15]) {
        const w = new THREE.Mesh(wheelGeo, wheelMat)
        w.rotation.z = Math.PI / 2
        w.position.set(wx, 0.46, wz)
        g.add(w)
      }
    }

    const hit = new THREE.Mesh(
      new THREE.BoxGeometry(3.2, 3.6, 10.6),
      new THREE.MeshBasicMaterial({ visible: false }),
    )
    hit.position.set(0, 1.8, 0.2)
    hit.userData = { kind: 'truck', id: truck.id, label: `Фура ${truck.code}` }
    g.add(hit)

    return g
  }

  private getInteractiveObjects(): THREE.Object3D[] {
    const objs: THREE.Object3D[] = []
    if (this.palletMesh) objs.push(this.palletMesh)
    if (this.freeCellMesh && this.freeCellMesh.visible) objs.push(this.freeCellMesh)
    for (const m of this.dockHitMeshes.values()) objs.push(m)
    for (const tv of this.truckVisuals.values()) objs.push(tv.group)
    for (const av of this.agvVisuals.values()) objs.push(av.group)
    return objs
  }

  private hitTest(clientX: number, clientY: number): { selection: Selection; label: string } | null {
    const rect = this.renderer.domElement.getBoundingClientRect()
    this.pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1
    this.pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1
    this.raycaster.setFromCamera(this.pointer, this.camera)

    const hits = this.raycaster.intersectObjects(this.getInteractiveObjects(), true)
    for (const hit of hits) {
      if (hit.object === this.palletMesh && hit.instanceId !== undefined) {
        const pid = this.palletIds[hit.instanceId]
        if (pid !== undefined) {
          const p = this.snapshot?.pallets.find((x) => x.id === pid)
          return {
            selection: { kind: 'pallet', id: pid },
            label: p ? `${p.code} · ${p.sku_name}` : `Паллета #${pid}`,
          }
        }
      }
      if (hit.object === this.freeCellMesh && hit.instanceId !== undefined) {
        const cid = this.freeCellIds[hit.instanceId]
        if (cid !== undefined) {
          const c = this.snapshot?.cells.find((x) => x.id === cid)
          return {
            selection: { kind: 'cell', id: cid },
            label: c ? `Свободная ячейка ${c.code}` : `Ячейка #${cid}`,
          }
        }
      }
      const ud = hit.object.userData as { kind?: 'dock' | 'truck' | 'agv'; id?: number; label?: string }
      if (ud?.kind && ud.id !== undefined) {
        return {
          selection: { kind: ud.kind, id: ud.id },
          label: ud.label ?? `${ud.kind} #${ud.id}`,
        }
      }
    }
    return null
  }

  private onPointerDown = (e: PointerEvent): void => {
    this.downPos = { x: e.clientX, y: e.clientY }
    this.flyTargetCam = null
    this.flyTargetLook = null
  }

  private onPointerUp = (e: PointerEvent): void => {
    const moved = Math.hypot(e.clientX - this.downPos.x, e.clientY - this.downPos.y)
    if (moved > 5) return
    const result = this.hitTest(e.clientX, e.clientY)
    this.callbacks.onSelect(result ? result.selection : null)
  }

  private onPointerMove = (e: PointerEvent): void => {
    const result = this.hitTest(e.clientX, e.clientY)
    this.renderer.domElement.style.cursor = result ? 'pointer' : 'grab'
    this.callbacks.onHover?.(result ? result.label : null)
  }

  private onContextLost = (e: Event): void => {
    e.preventDefault()
    this.callbacks.onWebGLFallback?.('WebGL контекст потерян — включён резервный 2D-режим')
  }

  private onVisibilityChange = (): void => {
    this.paused = document.hidden
    if (!this.paused) {
      this.lastTime = performance.now()
      this.startLoop()
    }
  }

  private handleResize = (): void => {
    if (this.disposed) return
    const w = this.container.clientWidth || window.innerWidth
    const h = this.container.clientHeight || window.innerHeight
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
    this.renderer.setSize(w, h)
  }

  private startLoop(): void {
    if (this.rafId !== null || this.disposed || this.paused) return
    const tick = (now: number) => {
      if (this.disposed || this.paused) {
        this.rafId = null
        return
      }
      const dt = Math.min(0.05, Math.max(0.001, (now - this.lastTime) / 1000))
      this.lastTime = now
      this.elapsed += dt

      const targetCut = this.roofCutaway ? 1 : 0
      if (Math.abs(this.cutawayProgress - targetCut) > 0.002) {
        this.cutawayProgress += (targetCut - this.cutawayProgress) * Math.min(1, dt * 8)
        this.roofGroup.position.y = this.cutawayProgress * 12
        const opacity = Math.max(0.04, 1 - this.cutawayProgress * 0.96)
        for (const m of this.roofMaterials) m.opacity = opacity
        this.roofGroup.visible = opacity > 0.06
      }

      const lerpK = Math.min(1, dt * 7)
      this.updatePalletMatrices(lerpK)
      for (const tv of this.truckVisuals.values()) {
        tv.group.position.lerp(tv.targetPos, lerpK)
        const dYaw = Math.atan2(
          Math.sin(tv.targetYaw - tv.group.rotation.y),
          Math.cos(tv.targetYaw - tv.group.rotation.y),
        )
        tv.group.rotation.y += dYaw * lerpK
      }

      // AGV smooth aisle glide + subtle live patrol offset when carrying
      for (const av of this.agvVisuals.values()) {
        const patrolZ = av.status === 'carrying' ? Math.sin(this.elapsed * 0.9 + av.phaseOffset) * 2.2 : 0
        const goal = this.tempObj.position.set(av.targetPos.x, 0.22, av.targetPos.z + patrolZ)
        av.group.position.lerp(goal, Math.min(1, dt * 2.2))
        av.beaconMat.emissiveIntensity = 1.1 + Math.sin(this.elapsed * 5 + av.phaseOffset) * 0.5
      }

      if (this.highlightRings.length > 0) {
        const pulse = 1.0 + Math.sin(this.elapsed * 4.5) * 0.14
        for (const r of this.highlightRings) {
          r.scale.set(pulse, pulse, 1)
        }
      }

      if (this.tempOverlayGroup.visible) {
        for (const entry of this.tempPadMaterials.values()) {
          if (entry.alert) {
            entry.mat.opacity = 0.25 + Math.abs(Math.sin(this.elapsed * 4.0)) * 0.35
          }
        }
      }

      if (this.flyTargetCam && this.flyTargetLook) {
        this.camera.position.lerp(this.flyTargetCam, Math.min(1, dt * 5.5))
        this.controls.target.lerp(this.flyTargetLook, Math.min(1, dt * 5.5))
        if (this.camera.position.distanceTo(this.flyTargetCam) < 0.15) {
          this.flyTargetCam = null
          this.flyTargetLook = null
        }
      }

      this.controls.update()
      this.renderer.render(this.scene, this.camera)
      this.rafId = requestAnimationFrame(tick)
    }
    this.rafId = requestAnimationFrame(tick)
  }

  private disposeObject3D(obj: THREE.Object3D): void {
    obj.traverse((node) => {
      if (node instanceof THREE.Mesh || node instanceof THREE.InstancedMesh) {
        node.geometry.dispose()
        if (Array.isArray(node.material)) {
          for (const m of node.material) m.dispose()
        } else {
          node.material.dispose()
        }
      }
    })
  }

  public dispose(): void {
    if (this.disposed) return
    this.disposed = true

    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId)
      this.rafId = null
    }
    this.resizeObserver.disconnect()
    document.removeEventListener('visibilitychange', this.onVisibilityChange)

    const dom = this.renderer.domElement
    dom.removeEventListener('pointerdown', this.onPointerDown)
    dom.removeEventListener('pointerup', this.onPointerUp)
    dom.removeEventListener('pointermove', this.onPointerMove)
    dom.removeEventListener('webglcontextlost', this.onContextLost)

    this.disposeObject3D(this.scene)
    this.controls.dispose()
    this.renderer.dispose()
    dom.remove()
  }
}
