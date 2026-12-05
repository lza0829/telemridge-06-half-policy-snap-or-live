<template>
  <div>
    <div class="page-head">
      <div>
        <h1>策略页</h1>
        <p>缓冲上限、软硬水位、补传窗秒、冻结总开关，以及半缓收口听法。</p>
      </div>
      <button class="secondary" @click="load">刷新</button>
    </div>

    <div class="panel" v-if="form">
      <div class="listen-head">
        <label class="listen-control" for="half-listen">
          <span class="listen-title">半缓收口听法</span>
          <select
            id="half-listen"
            data-testid="half-listen"
            v-model="form.half_listen"
            @change="saveListen"
          >
            <option value="跟起抄">跟起抄</option>
            <option value="跟现钉">跟现钉</option>
          </select>
        </label>
        <p class="listen-hint">
          决定半缓收口认哪一格：<b>跟起抄</b>只认半缓发起时抄下的「起手深度 / 起手硬水位」，
          之后再调低硬水位也否决不了已发起的半缓；<b>跟现钉</b>认收口当时的「现深度 / 现硬水位」，
          收口触硬即失败收口。本控件与下面的硬水位数字框是两枚独立控件。
        </p>
      </div>
      <p class="msg" :class="{ err: listenErr }">{{ listenMsg }}</p>
    </div>

    <div class="panel" v-if="form">
      <div class="row">
        <label>缓冲上限<input v-model.number="form.buffer_cap" type="number" /></label>
        <label>软水位<input v-model.number="form.soft_water" type="number" /></label>
        <label>硬水位<input v-model.number="form.hard_water" type="number" data-testid="hard-water" /></label>
        <label>补传窗秒<input v-model.number="form.replay_window_sec" type="number" /></label>
        <label
          >冻结
          <select v-model="form.frozen">
            <option>否</option>
            <option>是</option>
          </select>
        </label>
        <button @click="save">保存策略</button>
      </div>
      <p class="msg">
        水位读旁读：当前深度 {{ sideDepth }} · 本框硬水位 {{ form.hard_water }}（与 /水位读 同一个数）
      </p>
      <p class="msg" :class="{ err }">{{ msg }}</p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue";
import { api } from "../api";
const form = reactive({});
const saved = ref({});
const msg = ref("");
const err = ref(false);
const listenMsg = ref("");
const listenErr = ref(false);
const sideDepth = ref("—");

function snapshot() {
  return { ...form };
}
function restore() {
  Object.assign(form, saved.value);
}

async function loadSideRead() {
  try {
    const w = await api.get("/水位读");
    sideDepth.value = w.depth;
  } catch {
    sideDepth.value = "—";
  }
}

async function load() {
  err.value = false;
  msg.value = "";
  const data = await api.get("/策略页");
  Object.assign(form, data);
  saved.value = snapshot();
  await loadSideRead();
}

async function save() {
  err.value = false;
  msg.value = "";
  try {
    const r = await api.post("/策略页", {
      buffer_cap: form.buffer_cap,
      soft_water: form.soft_water,
      hard_water: form.hard_water,
      replay_window_sec: form.replay_window_sec,
      frozen: form.frozen,
      half_listen: form.half_listen,
    });
    Object.assign(form, r);
    saved.value = snapshot();
    msg.value = "策略已保存";
    await loadSideRead();
  } catch (e) {
    // 保存到一半失败/未确认：策略数字整体退回最后一次确认值，不留半截数字。
    restore();
    err.value = true;
    msg.value = `保存失败，策略数字已退回：${String(e.message || e)}`;
  }
}

async function saveListen() {
  listenErr.value = false;
  listenMsg.value = "";
  const previous = saved.value.half_listen;
  try {
    const r = await api.post("/策略页", { half_listen: form.half_listen });
    Object.assign(form, r);
    saved.value = snapshot();
    listenMsg.value = `半缓收口听法已拨到「${form.half_listen}」并记住`;
  } catch (e) {
    form.half_listen = previous;
    listenErr.value = true;
    listenMsg.value = `听法保存失败，已退回「${previous}」：${String(e.message || e)}`;
  }
}

onMounted(load);
</script>

<style scoped>
.listen-head {
  display: flex;
  flex-wrap: wrap;
  gap: 0.8rem 1.2rem;
  align-items: flex-start;
}
.listen-control {
  min-width: 12rem;
}
.listen-title {
  font-size: 0.95rem;
  font-weight: 700;
  color: var(--teal);
}
.listen-control select {
  min-width: 10rem;
  font-weight: 700;
}
.listen-hint {
  flex: 1 1 26rem;
  margin: 0;
  font-size: 0.84rem;
  line-height: 1.6;
  color: var(--mute);
}
</style>
