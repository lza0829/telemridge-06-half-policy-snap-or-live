#!/usr/bin/env python3
"""半缓收口听法 —— 全链路验收脚本（只打 HTTP，等价于按页面操作顺序驱动）。

覆盖题面要求的整条 beat：
  主袋半策己（跟起抄成功）、对照直入6甲（另袋、按当下硬水位）、
  半截半策半6（保存失败退回后停在进行中）、整页重进（新客户端重读持久化档）、
  甲乙往返（脊端乙的半缓不被甲收口改态、半策己仍挂甲）、
  第二笔同构半缓（拨到跟现钉后成败反转，中途调硬水位听法不自换）。

夹具数字（全新种子库：5 条在缓，depth=5；policy hard=30 soft=20）：
  笔1 半策己(甲)：起手 hard=10 / depth=5  -> 5<10 未触硬；
                  随后 hard 调低到 5        -> depth=5 >= 5 触硬。
                  听法=跟起抄 => 必须成功入缓（新 seq=6 在缓），收口硬另记 5。
  对照直入6甲：  跟起抄档下现况 depth=6/hard=5 触硬、背压=丢弃 => 直入被当下硬水位丢弃，
                  且不得改写半策己。
  半截半策半6：  发起后制造一次非法策略保存（400，硬水位仍 5），数字与半缓态均退回，
                  它一直停在“进行中”。
  笔2 第二笔(甲)：重进后档=跟现钉；起手 hard=10 / depth=6（笔1已入缓一条）-> 6<10；
                  中途 hard 10->8->6，到 6 时 depth=6>=6 触硬；
                  听法始终=跟现钉 => 必须失败收口（收口失败终态、无新入缓行、不留空壳）。
  脊端乙另有的半缓：全程进行中，甲的任何收口都不得改它。

运行：先起服务
  TELEMRIDGE_DB=/tmp/q-e2e.db /workspace/.venv/bin/uvicorn app.main:app --port 13100
  （在 /workspace/backend 下）然后
  python3 -I /workspace/scripts/e2e_half_listen.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from urllib.parse import quote

BASE = os.environ.get("E2E_BASE", "http://127.0.0.1:13100/api")

PASS = 0
FAIL = 0
FAILURES: list[str] = []


def check(name: str, cond: bool, detail: object = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}" + (f"  | {detail}" if detail not in ("", None) else ""))
    else:
        FAIL += 1
        FAILURES.append(name)
        print(f"  FAIL  {name}  | {detail}")


def call(method: str, path: str, body: dict | None = None):
    url = BASE + quote(path, safe="/?=&")
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"_raw": raw}


def get(path: str):
    return call("GET", path)[1]


def post(path: str, body: dict | None = None):
    return call("POST", path, body or {})


def half_by_id(rows, hid: int) -> dict:
    for h in rows:
        if h["id"] == hid:
            return h
    return {}


def buffer_payloads(rows, payload: str) -> list[dict]:
    return [r for r in rows if r.get("payload") == payload]


def main() -> int:
    print(f"== 半缓收口听法 E2E  against {BASE} ==")

    # ---------- 0. 种子基线与夹具数字 ----------
    print("\n[0] 种子基线 / 夹具数字写明")
    pol0 = get("/策略页")
    wm0 = get("/水位读")
    print(f"  种子 policy: hard={pol0['hard_water']} soft={pol0['soft_water']} bp={pol0['backpressure']} "
          f"listen={pol0.get('half_listen')}")
    print(f"  种子水位读: depth={wm0['depth']} hard={wm0['hard_water']} over_hard={wm0['over_hard']}")
    check("种子深度=5（5条在缓）", wm0["depth"] == 5, wm0["depth"])
    check("新控件字段存在且默认档=跟起抄", pol0.get("half_listen") == "跟起抄", pol0.get("half_listen"))
    check("水位读回传听法", wm0.get("half_listen") == "跟起抄", wm0.get("half_listen"))

    # 起手配置：硬水位调到 10（depth=5 < 10）
    st, pol = post("/策略页", {"hard_water": 10})
    check("策略保存 hard=10", st == 200 and pol["hard_water"] == 10, (st, pol))
    wm = get("/水位读")
    check("起手前 depth=5 < 起手硬=10（未触硬）", wm["depth"] == 5 and wm["hard_water"] == 10 and not wm["over_hard"], wm)
    check("策略页硬与水位读硬同为 10", get("/策略页")["hard_water"] == wm["hard_water"] == 10)

    # ---------- 1. 真实发起三笔半缓（甲主袋 / 乙另袋 / 半截） ----------
    print("\n[1] 从半缓途真实发起：半策己(甲)、脊端乙另半缓(乙)、半策半6(甲半截)")
    st, r1 = post("/半缓途/开始", {"device_id": 1, "payload": "半策己"})
    hid1 = r1.get("half_id")
    check("半策己发起成功并返回 half_id", st == 200 and isinstance(hid1, int), (st, r1))
    st, rb = post("/半缓途/开始", {"device_id": 2, "payload": "脊端乙另半缓"})
    hidB = rb.get("half_id")
    check("脊端乙半缓发起成功", st == 200 and isinstance(hidB, int), (st, rb))
    st, r6 = post("/半缓途/开始", {"device_id": 1, "payload": "半策半6"})
    hid6 = r6.get("half_id")
    check("半策半6发起成功", st == 200 and isinstance(hid6, int), (st, r6))

    halves = get("/半缓途")
    h1, hB, h6 = half_by_id(halves, hid1), half_by_id(halves, hidB), half_by_id(halves, hid6)
    check("半策己状态=进行中（真实发起，非改库）", h1.get("status") == "进行中", h1.get("status"))
    check("半策己起手两格同时抄到：start_depth=5 / start_hard=10",
          h1.get("start_depth") == 5 and h1.get("start_hard_water") == 10,
          {k: h1.get(k) for k in ("start_depth", "start_hard_water")})
    check("乙半缓挂在脊端乙(device_id=2)", hB.get("device_id") == 2 and hB.get("device_name") == "脊端乙",
          {k: hB.get(k) for k in ("device_id", "device_name")})
    check("半策半6起手格=5/10 且进行中",
          h6.get("start_depth") == 5 and h6.get("start_hard_water") == 10 and h6.get("status") == "进行中")

    # ---------- 2. 拨成跟起抄，调低硬水位到 5 => 触硬 ----------
    print("\n[2] 策略页拨『半缓收口听法=跟起抄』，硬水位 10->5，水位读须现硬压住现深度")
    st, p = post("/策略页", {"half_listen": "跟起抄"})
    check("听法拨到跟起抄并持久化返回", st == 200 and p.get("half_listen") == "跟起抄", (st, p))
    st, p = post("/策略页", {"hard_water": 5})
    check("硬水位调低到 5 保存成功", st == 200 and p["hard_water"] == 5, (st, p))
    wm = get("/水位读")
    check("水位读：depth=5 / hard=5 / over_hard=True（调低后变成触硬）",
          wm["depth"] == 5 and wm["hard_water"] == 5 and wm["over_hard"] is True, wm)
    pol_now = get("/策略页")
    check("策略页硬水位与水位读旁读是同一个数 5", pol_now["hard_water"] == wm["hard_water"] == 5,
          (pol_now["hard_water"], wm["hard_water"]))
    check("硬水位数字框之外，听法仍是独立新控件字段=跟起抄", pol_now.get("half_listen") == "跟起抄")

    # 旁读页只许读：不触发急抛/补传推送/回执写入
    for path in ("/补传窗", "/回执核", "/断线签", "/背压骨", "/稀样骨", "/对读脊"):
        _ = get(path)
    depth_before_close = get("/水位读")["depth"]
    check("旁读一拍后深度未被旁读动作改变", depth_before_close == 5, depth_before_close)

    # ---------- 3. 回半缓途收口半策己：跟起抄必须成功 ----------
    print("\n[3] 收口半策己（跟起抄；现况已触硬 5>=5）—— 成败只认起手两格")
    st, v1 = post("/半缓途/收口", {"half_id": hid1, "commit": True})
    print("  verdict:", json.dumps({k: v1.get(k) for k in
          ("mode", "passed", "half_status", "start_depth", "start_hard_water",
           "finish_depth", "finish_hard_water", "reason")}, ensure_ascii=False))
    check("收口请求 200", st == 200, (st, v1))
    check("裁决档=跟起抄", v1.get("mode") == "跟起抄", v1.get("mode"))
    check("跟起抄不受新硬水位否决：passed=True / half_status=已收口",
          v1.get("passed") is True and v1.get("half_status") == "已收口",
          (v1.get("passed"), v1.get("half_status"), v1.get("reason")))
    check("裁决回显起手格 5<10、收口格硬=5 分两格",
          v1.get("start_depth") == 5 and v1.get("start_hard_water") == 10
          and v1.get("finish_hard_water") == 5 and v1.get("finish_depth") == 5,
          {k: v1.get(k) for k in ("start_depth", "start_hard_water", "finish_hard_water", "finish_depth")})
    check("成功后走旧入缓写入：admit.ok 且 seq=6 在缓",
          (v1.get("admit") or {}).get("ok") is True and (v1.get("admit") or {}).get("seq") == 6
          and (v1.get("admit") or {}).get("status") == "在缓", v1.get("admit"))

    halves = get("/半缓途")
    h1 = half_by_id(halves, hid1)
    check("半策己最终态=已收口，且落了收口听法/收口硬两格",
          h1.get("status") == "已收口" and h1.get("listen_mode") == "跟起抄"
          and h1.get("finish_hard_water") == 5 and bool(h1.get("close_reason")),
          {k: h1.get(k) for k in ("status", "listen_mode", "finish_hard_water", "close_reason")})

    rows = get("/入缓条")
    new_rows = buffer_payloads(rows, "半策己")
    check("入缓条出现半策己新行（甲，在缓）",
          len(new_rows) == 1 and new_rows[0]["device_id"] == 1 and new_rows[0]["status"] == "在缓"
          and new_rows[0]["seq"] == 6,
          [ {k: r.get(k) for k in ("seq", "device_id", "payload", "status")} for r in new_rows])
    wm = get("/水位读")
    check("入缓新行计入深度：depth 5->6，硬仍=5 仍触硬", wm["depth"] == 6 and wm["hard_water"] == 5 and wm["over_hard"], wm)

    # 背压骨不得按新硬水位把该行标成应拒/改态
    bp = get("/背压骨")
    row_after = buffer_payloads(get("/入缓条"), "半策己")
    check("背压骨策略仍为丢弃且硬=5（未改降采样）", bp.get("backpressure") == "丢弃" and bp.get("downsample_n") == 3
          and bp.get("hard_water") == 5, {k: bp.get(k) for k in ("backpressure", "downsample_n", "hard_water")})
    check("跟起抄成功行在入缓条仍为『在缓』，未被背压骨改标应拒/丢弃",
          len(row_after) == 1 and row_after[0]["status"] == "在缓", row_after)

    # 乙的半缓与半截半6 不得被甲这次收口改态
    hB = half_by_id(get("/半缓途"), hidB)
    h6 = half_by_id(get("/半缓途"), hid6)
    check("脊端乙另有的半缓仍是进行中、无收口格（未被甲收口改态）",
          hB.get("status") == "进行中" and hB.get("finish_hard_water") is None and hB.get("listen_mode") is None,
          {k: hB.get(k) for k in ("status", "finish_hard_water", "listen_mode")})
    check("半策半6仍是进行中（这一下先停住）", h6.get("status") == "进行中", h6.get("status"))

    # ---------- 4. 对照：直入6甲另袋，跟起抄档下仍按当下硬水位 ----------
    print("\n[4] 对照直入6甲：不经过半缓途控件，两档之下都按当下硬水位走")
    st, d1 = post("/入缓条", {"device_id": 1, "payload": "直入6甲"})
    check("跟起抄档+现况触硬：直入6甲被当下硬水位裁决（丢弃），不进在缓",
          st == 200 and d1.get("ok") is False and d1.get("status") == "丢弃" and d1.get("reason") == "硬水位丢弃",
          (st, d1))
    check("直入被拒后入缓条没有『直入6甲』在缓行",
          all(r["status"] != "在缓" for r in buffer_payloads(get("/入缓条"), "直入6甲")),
          buffer_payloads(get("/入缓条"), "直入6甲"))
    h1b = half_by_id(get("/半缓途"), hid1)
    check("直入另袋操作没有改写半策己结论（仍已收口/跟起抄）",
          h1b.get("status") == "已收口" and h1b.get("listen_mode") == "跟起抄", h1b.get("status"))

    # ---------- 5. 硬水位保存失败：策略数字与半缓态一起退回 ----------
    print("\n[5] 硬水位保存到一半失败（非法背压触发 400，服务端事务回滚）")
    st, bad = post("/策略页", {"hard_water": 99, "backpressure": "乱档"})
    check("非法策略保存被拒 400", st == 400, (st, bad))
    pol_after_bad = get("/策略页")
    check("失败后策略硬水位退回 5（没有变成 99）", pol_after_bad["hard_water"] == 5, pol_after_bad["hard_water"])
    check("失败后听法仍是跟起抄", pol_after_bad.get("half_listen") == "跟起抄")
    h6 = half_by_id(get("/半缓途"), hid6)
    check("半策半6与策略数字一起停在这一下：仍进行中", h6.get("status") == "进行中", h6.get("status"))

    # 非法听法值也必须被拒且不改档
    st, badl = post("/策略页", {"half_listen": "随便听"})
    check("非法听法档被拒 400", st == 400, (st, badl))
    check("非法听法未污染当前档（仍跟起抄）", get("/策略页").get("half_listen") == "跟起抄")

    # ---------- 6. 拨到对面『跟现钉』，整页重进（新客户端重读） ----------
    print("\n[6] 把听法拨到对面=跟现钉；模拟整页关掉再进（无会话状态的新请求重读）")
    st, p = post("/策略页", {"half_listen": "跟现钉"})
    check("听法拨到跟现钉", st == 200 and p.get("half_listen") == "跟现钉", (st, p))

    # “整页重进”：用全新读取序列核对持久化与全部对账
    pol_re = get("/策略页")
    wm_re = get("/水位读")
    halves_re = get("/半缓途")
    h1_re, h6_re, hB_re = half_by_id(halves_re, hid1), half_by_id(halves_re, hid6), half_by_id(halves_re, hidB)
    check("重进后听法仍停在原档=跟现钉（后端持久化）", pol_re.get("half_listen") == "跟现钉"
          and wm_re.get("half_listen") == "跟现钉", (pol_re.get("half_listen"), wm_re.get("half_listen")))
    check("重进后对账：半策己=已收口/起手5·10/收口硬5/入缓有行",
          h1_re.get("status") == "已收口" and h1_re.get("start_depth") == 5
          and h1_re.get("start_hard_water") == 10 and h1_re.get("finish_hard_water") == 5
          and len(buffer_payloads(get("/入缓条"), "半策己")) == 1)
    check("重进后对账：半策半6仍进行中、乙半缓仍进行中",
          h6_re.get("status") == "进行中" and hB_re.get("status") == "进行中")
    check("重进后策略页硬与水位读硬仍同一个数 5", pol_re["hard_water"] == wm_re["hard_water"] == 5)
    v = get("/对读脊")
    check("对读脊投影带上半缓听法=跟现钉", "半缓听法=跟现钉" in (v.get("projection") or {}).get("projection", ""),
          (v.get("projection") or {}).get("projection"))

    # ---------- 7. 甲乙往返：端名册到乙再回甲 ----------
    print("\n[7] 端名册转到乙再转回甲（在线态旁读/操作），半策己结论仍在且挂甲")
    devs = get("/端名册")
    check("端名册有脊端甲(id1)/脊端乙(id2)",
          {d["id"]: d["name"] for d in devs}.get(1) == "脊端甲"
          and {d["id"]: d["name"] for d in devs}.get(2) == "脊端乙",
          [(d["id"], d["name"]) for d in devs])
    st, _ = post("/端名册/在线", {"device_id": 2})
    check("名册切到乙并标在线", st == 200, st)
    st, _ = post("/端名册/在线", {"device_id": 1})
    check("名册转回甲并标在线", st == 200, st)
    halves_rm = get("/半缓途")
    h1_rm = half_by_id(halves_rm, hid1)
    hB_rm = half_by_id(halves_rm, hidB)
    check("甲乙往返后半策己收口结论还在，名册上仍挂脊端甲",
          h1_rm.get("status") == "已收口" and h1_rm.get("device_id") == 1
          and h1_rm.get("device_name") == "脊端甲" and h1_rm.get("listen_mode") == "跟起抄",
          {k: h1_rm.get(k) for k in ("status", "device_id", "device_name", "listen_mode")})
    check("乙上另有的半缓在往返后仍进行中、未被甲收口改态", hB_rm.get("status") == "进行中", hB_rm.get("status"))

    # ---------- 8. 紧接着的第二笔同构半缓（跟现钉），中途调硬，成败必须反转 ----------
    print("\n[8] 第二笔同构半缓：跟现钉下成败必须与笔1反过来")
    # 现深度=6（种子5+半策己入缓1；直入被拒未加行）。先把起手硬抬到 10：6<10。
    st, p = post("/策略页", {"hard_water": 10})
    check("笔2起手配置 hard=10；现深度=6 < 10 未触硬",
          st == 200 and p["hard_water"] == 10 and get("/水位读")["depth"] == 6
          and get("/水位读")["over_hard"] is False, (st, p, get("/水位读")))
    st, r2 = post("/半缓途/开始", {"device_id": 1, "payload": "第二笔半缓"})
    hid2 = r2.get("half_id")
    h2 = half_by_id(get("/半缓途"), hid2)
    check("第二笔真实发起，起手格=depth6/hard10",
          st == 200 and h2.get("start_depth") == 6 and h2.get("start_hard_water") == 10
          and h2.get("status") == "进行中", (st, h2))

    # 中途只动软水位（硬不动）：不得冒充/触发跟现钉重裁，听法也不得自换
    st, p = post("/策略页", {"soft_water": 1})
    check("中途只动软水位：硬仍=10、听法仍=跟现钉",
          st == 200 and p["hard_water"] == 10 and p.get("half_listen") == "跟现钉"
          and get("/策略页").get("half_listen") == "跟现钉", (st, p))

    # 中途再调硬水位 10 -> 8 -> 6；听法必须始终是跟现钉
    for target in (8, 6):
        st, p = post("/策略页", {"hard_water": target})
        pol_mid = get("/策略页")
        check(f"中途调硬到 {target}：保存成功且听法不自己换档（仍跟现钉）",
              st == 200 and pol_mid["hard_water"] == target and pol_mid.get("half_listen") == "跟现钉",
              (st, pol_mid.get("hard_water"), pol_mid.get("half_listen")))
    wm2 = get("/水位读")
    check("笔2收口前水位读：depth=6/hard=6 已触硬",
          wm2["depth"] == 6 and wm2["hard_water"] == 6 and wm2["over_hard"] is True, wm2)

    st, v2 = post("/半缓途/收口", {"half_id": hid2, "commit": True})
    print("  verdict:", json.dumps({k: v2.get(k) for k in
          ("mode", "passed", "half_status", "start_depth", "start_hard_water",
           "finish_depth", "finish_hard_water", "reason")}, ensure_ascii=False))
    check("笔2收口请求 200", st == 200, (st, v2))
    check("笔2裁决档=跟现钉", v2.get("mode") == "跟现钉", v2.get("mode"))
    check("跟现钉收口触硬 => passed=False 且 half_status=收口失败（不得按起抄入缓）",
          v2.get("passed") is False and v2.get("half_status") == "收口失败",
          (v2.get("passed"), v2.get("half_status"), v2.get("reason")))
    check("笔2两格分记：起手 6/10，收口硬=6/现深度=6",
          v2.get("start_depth") == 6 and v2.get("start_hard_water") == 10
          and v2.get("finish_hard_water") == 6 and v2.get("finish_depth") == 6,
          {k: v2.get(k) for k in ("start_depth", "start_hard_water", "finish_hard_water", "finish_depth")})
    check("笔2失败不写入入缓（admit=None）", v2.get("admit") is None, v2.get("admit"))

    h2f = half_by_id(get("/半缓途"), hid2)
    check("跟现钉失败后终态=收口失败，不留进行中的空壳",
          h2f.get("status") == "收口失败" and h2f.get("listen_mode") == "跟现钉"
          and h2f.get("finish_hard_water") == 6,
          {k: h2f.get(k) for k in ("status", "listen_mode", "finish_hard_water")})
    check("入缓条没有第二笔半缓新行", buffer_payloads(get("/入缓条"), "第二笔半缓") == [])
    check("笔2失败后深度仍=6（没有偷偷入缓）", get("/水位读")["depth"] == 6)

    # 成败反转对照
    check("反转成立：笔1跟起抄=已收口入缓；笔2跟现钉=收口失败无行",
          half_by_id(get("/半缓途"), hid1)["status"] == "已收口"
          and half_by_id(get("/半缓途"), hid2)["status"] == "收口失败"
          and len(buffer_payloads(get("/入缓条"), "半策己")) == 1
          and buffer_payloads(get("/入缓条"), "第二笔半缓") == [])

    # 跟现钉档下直入仍按当下硬（H=6/D=6 触硬，丢弃）
    st, d2 = post("/入缓条", {"device_id": 1, "payload": "直入6甲现钉档"})
    check("跟现钉档+触硬：直入同样按当下硬水位被丢弃",
          st == 200 and d2.get("ok") is False and d2.get("status") == "丢弃", (st, d2))
    check("两次直入对照都没有改写任何半缓终态",
          half_by_id(get("/半缓途"), hid1)["status"] == "已收口"
          and half_by_id(get("/半缓途"), hid2)["status"] == "收口失败"
          and half_by_id(get("/半缓途"), hid6)["status"] == "进行中"
          and half_by_id(get("/半缓途"), hidB)["status"] == "进行中")

    # ---------- 9. 终态整页重进总对账 ----------
    print("\n[9] 最终整页重进总对账")
    pol_f = get("/策略页")
    wm_f = get("/水位读")
    all_h = get("/半缓途")
    check("终态听法仍=跟现钉", pol_f.get("half_listen") == "跟现钉" and wm_f.get("half_listen") == "跟现钉")
    check("终态策略硬=水位读硬（同一数 6）", pol_f["hard_water"] == wm_f["hard_water"] == 6,
          (pol_f["hard_water"], wm_f["hard_water"]))
    check("半策己终态/格子/入缓行全部对得上",
          (lambda h: h["status"] == "已收口" and h["listen_mode"] == "跟起抄"
           and h["start_hard_water"] == 10 and h["finish_hard_water"] == 5)
          (half_by_id(all_h, hid1))
          and len(buffer_payloads(get("/入缓条"), "半策己")) == 1)
    check("第二笔终态/格子/无行全部对得上",
          (lambda h: h["status"] == "收口失败" and h["listen_mode"] == "跟现钉"
           and h["start_hard_water"] == 10 and h["finish_hard_water"] == 6)
          (half_by_id(all_h, hid2))
          and buffer_payloads(get("/入缓条"), "第二笔半缓") == [])
    check("半策半6停在进行中；乙半缓仍进行中",
          half_by_id(all_h, hid6)["status"] == "进行中"
          and half_by_id(all_h, hidB)["status"] == "进行中")

    print(f"\n== 结果：{PASS} 通过 / {FAIL} 失败 ==")
    if FAILURES:
        print("失败项：")
        for n in FAILURES:
            print("  -", n)
        return 1
    print("全部验收通过 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
