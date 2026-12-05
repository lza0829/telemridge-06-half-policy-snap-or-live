<template>
  <div>
    <div class="page-head">
      <div>
        <h1>半缓途</h1>
        <p>半截入缓在途：发起时抄下起手深度与起手硬水位；收口按策略页所选听法裁决，可收口提交或回退。</p>
      </div>
      <button class="secondary" @click="load">刷新</button>
    </div>
    <div class="panel">
      <div class="row">
        <label>端编号<input v-model.number="deviceId" type="number" min="1" /></label>
        <label>载荷<input v-model="payload" placeholder="如 半策己" /></label>
        <button @click="start">开始半缓</button>
      </div>
      <p class="msg" :class="{ err }">{{ msg }}</p>
    </div>
    <div class="panel table-scroll">
      <table>
        <thead>
          <tr>
            <th>编号</th>
            <th>端</th>
            <th>载荷</th>
            <th>态</th>
            <th>起手深度</th>
            <th>起手硬水位</th>
            <th>收口时硬水位</th>
            <th>收口听法</th>
            <th>裁决说明</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="h in rows" :key="h.id" :data-half-id="h.id">
            <td>{{ h.id }}</td>
            <td>{{ h.device_name }}</td>
            <td>{{ h.payload }}</td>
            <td><span class="tag" :class="statusClass(h.status)">{{ h.status }}</span></td>
            <td class="mono">{{ h.start_depth ?? "—" }}</td>
            <td class="mono">{{ h.start_hard_water ?? "—" }}</td>
            <td class="mono">{{ h.finish_hard_water ?? "—" }}</td>
            <td><span class="tag" v-if="h.listen_mode">{{ h.listen_mode }}</span><span v-else>—</span></td>
            <td class="reason" :title="h.close_reason || ''">{{ h.close_reason || "—" }}</td>
            <td class="row" v-if="h.status === '进行中'">
              <button :data-testid="`half-finish-${h.id}`" @click="finish(h.id, true)">收口提交</button>
              <button class="secondary" :data-testid="`half-rollback-${h.id}`" @click="finish(h.id, false)">
                回退
              </button>
            </td>
            <td v-else></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";
const rows = ref([]);
const deviceId = ref(1);
const payload = ref("半缓样");
const msg = ref("");
const err = ref(false);

function statusClass(status) {
  if (status === "已收口") return "ok";
  if (status === "收口失败") return "bad";
  if (status === "已回退") return "warn";
  return "";
}

async function load() {
  rows.value = await api.get("/半缓途");
}
async function start() {
  err.value = false;
  try {
    const r = await api.post("/半缓途/开始", {
      device_id: deviceId.value,
      payload: payload.value,
    });
    msg.value = `半缓 #${r.half_id} 已真实发起，起手两格已抄录`;
    await load();
  } catch (e) {
    err.value = true;
    msg.value = String(e.message || e);
  }
}
async function finish(id, commit) {
  err.value = false;
  try {
    const r = await api.post("/半缓途/收口", { half_id: id, commit });
    if (commit) {
      const verdict =
        r.passed === false
          ? `#${id} 收口未通过（${r.mode}）：${r.reason}`
          : `#${id} 收口完成（${r.mode}）：${r.reason}`;
      msg.value = verdict;
      err.value = r.passed === false;
    } else {
      msg.value = `#${id} 已人工回退`;
    }
    await load();
  } catch (e) {
    err.value = true;
    msg.value = String(e.message || e);
    await load();
  }
}
onMounted(load);
</script>

<style scoped>
.table-scroll {
  overflow-x: auto;
}
.reason {
  max-width: 26rem;
  font-size: 0.8rem;
  color: var(--mute);
  word-break: break-all;
}
</style>
