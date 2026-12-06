<script setup>
import { useRoute } from 'vue-router'
import { siteFeatures } from './services/siteFeatures.js'

const route = useRoute()
</script>

<template>
  <section class="page-wrap">
    <h1>功能暂不可用</h1>
    <p>{{ siteFeatures[route.query.feature]?.maintenance_message || '请稍后再试。' }}</p>
    <router-link to="/">返回首页</router-link>
  </section>
</template>
