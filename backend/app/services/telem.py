from __future__ import annotations
import sqlite3
from app.services.common import now


# 半缓收口听法（策略页新控件的两档，持久化在 policy.half_listen）
LISTEN_START = "跟起抄"  # 认起手已抄下的硬水位与深度
LISTEN_NOW = "跟现钉"    # 认收口当时的现硬水位与现深度
LISTEN_MODES = (LISTEN_START, LISTEN_NOW)


def get_policy(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM policy WHERE id=1").fetchone()


def active_depth(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM buffer_rows WHERE status IN ('在缓','待补')"
    ).fetchone()
    return int(row["c"] or 0)


def next_seq(conn: sqlite3.Connection, device_id: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(seq),0) AS m FROM buffer_rows WHERE device_id=?",
        (device_id,),
    ).fetchone()
    return int(row["m"] or 0) + 1


def add_event(conn: sqlite3.Connection, device_id: int | None, kind: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
        (device_id, kind, detail, now()),
    )


def refresh_verify(conn: sqlite3.Connection) -> None:
    pol = get_policy(conn)
    depth = active_depth(conn)
    online = conn.execute("SELECT COUNT(*) AS c FROM devices WHERE online='是'").fetchone()["c"]
    pending = conn.execute("SELECT COALESCE(SUM(pending),0) AS c FROM disconnects").fetchone()["c"]
    acked = conn.execute("SELECT COUNT(*) AS c FROM acks").fetchone()["c"]
    proj = (
        f"深度={depth}/{pol['buffer_cap']};软={pol['soft_water']};硬={pol['hard_water']};"
        f"背压={pol['backpressure']};稀样每{pol['downsample_n']}条;"
        f"半缓听法={pol['half_listen']};"
        f"在线端={online};断线积压={pending};回执数={acked}"
    )
    conn.execute("DELETE FROM verify_proj")
    conn.execute(
        "INSERT INTO verify_proj(kind, projection, at) VALUES (?,?,?)",
        ("综合", proj, now()),
    )


def should_downsample(conn: sqlite3.Connection, device_id: int, seq: int) -> bool:
    pol = get_policy(conn)
    n = max(1, int(pol["downsample_n"]))
    if pol["backpressure"] != "降采样":
        return False
    return seq % n != 1


def insert_buffer_sample(conn: sqlite3.Connection, device_id: int, payload: str) -> dict:
    """旧的入缓写入本体：分配 seq、按断线态落 在缓/待补、记事件。

    直入（/入缓条）与半缓跟起抄放行后的收口写入共用这一条写路径，
    区别只在调用前的水位裁决口径。
    """
    seq = next_seq(conn, device_id)
    disc = conn.execute(
        "SELECT since FROM disconnects WHERE device_id=?", (device_id,)
    ).fetchone()
    offline = disc and disc["since"]

    status = "待补" if offline else "在缓"
    conn.execute(
        "INSERT INTO buffer_rows(device_id, seq, payload, status, at) VALUES (?,?,?,?,?)",
        (device_id, seq, payload, status, now()),
    )
    if offline:
        conn.execute(
            "UPDATE disconnects SET pending=pending+1 WHERE device_id=?",
            (device_id,),
        )
    add_event(conn, device_id, "入缓", f"seq={seq}|{status}")
    return {
        "ok": True,
        "reason": "已入缓",
        "status": status,
        "seq": seq,
        "depth": active_depth(conn),
    }


def admit_sample(conn: sqlite3.Connection, device_id: int, payload: str) -> dict:
    """直入入缓：永远按收口/写入当时的现行硬水位与背压骨裁决（旧路径不变）。"""
    pol = get_policy(conn)
    if pol["frozen"] == "是":
        return {"ok": False, "reason": "策略冻结", "status": "拒收"}
    depth = active_depth(conn)
    seq = next_seq(conn, device_id)

    if depth >= int(pol["hard_water"]):
        mode = pol["backpressure"]
        if mode == "丢弃":
            add_event(conn, device_id, "背压丢弃", f"seq={seq}|depth={depth}")
            refresh_verify(conn)
            return {"ok": False, "reason": "硬水位丢弃", "status": "丢弃", "seq": seq}
        if mode == "降采样" and should_downsample(conn, device_id, seq):
            add_event(conn, device_id, "稀样跳过", f"seq={seq}")
            refresh_verify(conn)
            return {"ok": False, "reason": "稀样跳过", "status": "稀样", "seq": seq}
        if mode == "拒收":
            add_event(conn, device_id, "背压拒收", f"seq={seq}|depth={depth}")
            refresh_verify(conn)
            return {"ok": False, "reason": "硬水位拒收", "status": "拒收", "seq": seq}

    result = insert_buffer_sample(conn, device_id, payload)
    refresh_verify(conn)
    return result


def start_half(conn: sqlite3.Connection, device_id: int, payload: str) -> int:
    """半缓途真实发起：把起手这一拍的深度与硬水位两格同时抄进半缓行。"""
    pol = get_policy(conn)
    start_hard = int(pol["hard_water"])
    start_depth = active_depth(conn)
    cur = conn.execute(
        """
        INSERT INTO half_ingest
            (device_id, payload, status, at, start_depth, start_hard_water)
        VALUES (?, ?, '进行中', ?, ?, ?)
        """,
        (device_id, payload, now(), start_depth, start_hard),
    )
    half_id = int(cur.lastrowid)
    add_event(
        conn,
        device_id,
        "半缓起",
        f"id={half_id}|{payload}|起手深度={start_depth}|起手硬水位={start_hard}",
    )
    return half_id


def _listen_mode(conn: sqlite3.Connection) -> str:
    mode = get_policy(conn)["half_listen"]
    return mode if mode in LISTEN_MODES else LISTEN_START


def close_half(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    """半缓收口的后端裁决：按策略页当前所选听法决定认起抄格还是认当下格。

    - 跟起抄：成败只认发起时抄下的 start_depth / start_hard_water；
      之后调低硬水位不能否决这笔已发起的半缓。放行后走旧入缓写入。
    - 跟现钉：认收口当时的现行硬水位与当前深度；已触硬则失败收口，
      不写入入缓条、不留进行中空壳；未触硬则与直入同走当下裁决。
    收口时的现硬水位单独记入 finish_hard_water，与起手硬水位分两格。
    """
    half_id = int(row["id"])
    device_id = int(row["device_id"])
    payload = row["payload"]
    mode = _listen_mode(conn)

    cur_hard = int(get_policy(conn)["hard_water"])
    cur_depth = active_depth(conn)
    start_hard = row["start_hard_water"]
    start_depth = row["start_depth"]
    # 兼容迁移前的旧半缓行：没有起手格时以发起当拍现读补底（新流程不会走到）。
    if start_hard is None:
        start_hard = cur_hard
    if start_depth is None:
        start_depth = cur_depth
    start_hard = int(start_hard)
    start_depth = int(start_depth)

    basis = {
        "mode": mode,
        "start_depth": start_depth,
        "start_hard_water": start_hard,
        "finish_depth": cur_depth,
        "finish_hard_water": cur_hard,
    }

    def finish(status: str, reason: str, admit: dict | None, passed: bool) -> dict:
        conn.execute(
            """
            UPDATE half_ingest
               SET status=?, finish_hard_water=?, listen_mode=?, close_reason=?
             WHERE id=?
            """,
            (status, cur_hard, mode, reason, half_id),
        )
        add_event(
            conn,
            device_id,
            "半缓收口" if passed else "半缓收口失败",
            f"id={half_id}|{reason}",
        )
        refresh_verify(conn)
        return {
            **basis,
            "ok": passed,
            "passed": passed,
            "half_status": status,
            "reason": reason,
            "admit": admit,
        }

    if mode == LISTEN_START:
        if start_depth >= start_hard:
            return finish(
                "收口失败",
                f"跟起抄：起手深度{start_depth}≥起手硬水位{start_hard}，起手本已触硬，不予收口入缓",
                None,
                False,
            )
        admit = insert_buffer_sample(conn, device_id, payload)
        return finish(
            "已收口",
            f"跟起抄：起手深度{start_depth}<起手硬水位{start_hard}，只认起抄两格放行；"
            f"收口时现硬={cur_hard}、现深度={cur_depth} 不回溯否决",
            admit,
            bool(admit.get("ok")),
        )

    # LISTEN_NOW 跟现钉
    if cur_depth >= cur_hard:
        return finish(
            "收口失败",
            f"跟现钉：收口当时深度{cur_depth}≥现硬水位{cur_hard}已触硬，"
            f"不得按起抄成功入缓，失败收口（不起新入缓行）",
            None,
            False,
        )
    admit = admit_sample(conn, device_id, payload)
    passed = bool(admit.get("ok"))
    return finish(
        "已收口" if passed else "收口失败",
        f"跟现钉：收口当时深度{cur_depth}<现硬水位{cur_hard}未触硬，按当下裁决入缓"
        if passed
        else f"跟现钉：收口当时未触硬但背压裁决未放行：{admit.get('reason')}",
        admit,
        passed,
    )
