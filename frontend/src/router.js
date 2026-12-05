import { createRouter, createWebHistory } from "vue-router";
import Devices from "./views/Devices.vue";
import Ingest from "./views/Ingest.vue";
import Backpressure from "./views/Backpressure.vue";
import Downsample from "./views/Downsample.vue";
import Replay from "./views/Replay.vue";
import Watermark from "./views/Watermark.vue";
import Acks from "./views/Acks.vue";
import Disconnect from "./views/Disconnect.vue";
import Half from "./views/Half.vue";
import ForceDrop from "./views/ForceDrop.vue";
import Policy from "./views/Policy.vue";
import Verify from "./views/Verify.vue";

const routes = [
  { path: "/", redirect: "/端名册" },
  { path: "/端名册", component: Devices, meta: { title: "端名册" } },
  { path: "/入缓条", component: Ingest, meta: { title: "入缓条" } },
  { path: "/背压骨", component: Backpressure, meta: { title: "背压骨" } },
  { path: "/稀样骨", component: Downsample, meta: { title: "稀样骨" } },
  { path: "/补传窗", component: Replay, meta: { title: "补传窗" } },
  { path: "/水位读", component: Watermark, meta: { title: "水位读" } },
  { path: "/回执核", component: Acks, meta: { title: "回执核" } },
  { path: "/断线签", component: Disconnect, meta: { title: "断线签" } },
  { path: "/半缓途", component: Half, meta: { title: "半缓途" } },
  { path: "/急抛钮", component: ForceDrop, meta: { title: "急抛钮" } },
  { path: "/策略页", component: Policy, meta: { title: "策略页" } },
  { path: "/对读脊", component: Verify, meta: { title: "对读脊" } },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

// 中文路由在地址栏/刷新/直接重进时可能以百分号编码形式出现
// （如 /%E7%AD%96%E7%95%A5%E9%A1%B5），history 模式按编码串匹配不到
// 路由记录。这里把未匹配的编码路径归一化回中文路径再导航一次，
// 保证「关掉页面再直接进策略页/半缓途」仍能落到对应页面。
router.beforeEach((to) => {
  if (to.matched.length > 0) return true;
  const raw = `${window.location.pathname}${window.location.search}`;
  let decoded = raw;
  try {
    decoded = decodeURIComponent(raw);
  } catch {
    return true;
  }
  if (decoded !== raw) {
    return decoded;
  }
  return true;
});

export default router;
