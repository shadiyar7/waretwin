<script setup lang="ts">
import { useWarehouseStore } from '../stores/warehouse'
import TopBar from '../components/TopBar.vue'
import KpiStrip from '../components/KpiStrip.vue'
import InspectorPanel from '../components/InspectorPanel.vue'
import EventFeed from '../components/EventFeed.vue'
import ReplayBar from '../components/ReplayBar.vue'
import WarehouseCanvas from '../components/WarehouseCanvas.vue'
import Fallback2DView from '../components/Fallback2DView.vue'

const store = useWarehouseStore()
</script>

<template>
  <div class="relative w-full h-full overflow-hidden bg-slate-100">
    <WarehouseCanvas v-if="store.viewMode === '3d'" />
    <Fallback2DView v-else />

    <TopBar />
    <KpiStrip v-if="store.viewMode === '3d'" />
    <InspectorPanel v-if="store.viewMode === '3d'" />
    <EventFeed v-if="store.viewMode === '3d'" />
    <ReplayBar v-if="store.viewMode === '3d' && store.replayOpen" />
  </div>
</template>
