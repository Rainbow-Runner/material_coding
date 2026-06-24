<template>
  <div v-if="!auth.isLoggedIn" class="app-layout">
    <router-view />
  </div>
  <div v-else class="app-layout">
    <Sidebar />
    <main class="main-content">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import { useAuthStore } from './stores/auth.js'
import Sidebar from './components/Sidebar.vue'
const auth = useAuthStore()
</script>
