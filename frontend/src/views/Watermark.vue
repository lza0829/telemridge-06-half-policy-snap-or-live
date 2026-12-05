<template>
  <div>
    <div class="page-head">
      <div>
        <h1>水位读</h1>
        <p>当前缓冲深度相对软硬水位。</p>
      </div>
      <button class="secondary" @click="load">刷新</button>
    </div>
    <div class="hero-strip" v-if="w">
      <div class="stat"><b>{{ w.depth }}</b><span>当前深度</span></div>
      <div class="stat"><b>{{ w.soft_water }}</b><span>软水位</span></div>
      <div class="stat"><b>{{ w.hard_water }}</b><span>硬水位</span></div>
      <div class="stat"><b>{{ w.buffer_cap }}</b><span>缓冲上限</span></div>
    </div>
    <div class="panel" v-if="w">
      <p>
        半缓收口听法：
        <span class="tag" data-testid="watermark-listen">{{ w.half_listen || "跟起抄" }}</span>
        <span class="listen-note">
          {{
            w.half_listen === "跟现钉"
              ? "跟现钉：半缓收口按本页当前深度与当前硬水位裁决。"
              : "跟起抄：已发起半缓按其起手抄下的深度/硬水位裁决，本页现数仅作旁读。"
          }}
        </span>
      </p>
      <p>
        软水位：
        <span class="tag" :class="w.over_soft ? 'warn' : 'ok'">{{ w.over_soft ? "已过" : "未过" }}</span>
        硬水位：
        <span class="tag" :class="w.over_hard ? 'bad' : 'ok'" data-testid="watermark-hard-state">{{
          w.over_hard ? "已触硬" : "未触硬"
        }}</span>
      </p>
      <p class="msg">
        旁读对账：策略页硬水位数字框与本页硬水位同为 <b class="mono">{{ w.hard_water }}</b>；
        本页深度 <b class="mono">{{ w.depth }}</b> 与跟现钉收口裁决使用同一读数。
      </p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";
const w = ref(null);
async function load() {
  w.value = await api.get("/水位读");
}
onMounted(load);
</script>

<style scoped>
.listen-note {
  margin-left: 0.5rem;
  font-size: 0.84rem;
  color: var(--mute);
}
</style>
