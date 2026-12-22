"""Independent SI/mm calculations for explicitly scoped automation reviews."""
import json
import math as m
import re
import sys
from pathlib import Path


def require(ok, why):
    if not ok:
        raise ValueError(why)


def num(x, low=0, inclusive=False):
    require(type(x) in (int, float) and m.isfinite(x) and
            (x >= low if inclusive else x > low), f"数值越界 {x}")
    return x


def count(x):
    require(type(x) is int and x > 0, "需要正整数")
    return x


def equal(a, b, why, tol=1e-7):
    require(m.isclose(num(a, -m.inf), num(b, -m.inf), abs_tol=tol, rel_tol=0), why)


def labels(xs):
    require(isinstance(xs, list) and xs and all(isinstance(x, str) and x.strip() for x in xs)
            and len(set(xs)) == len(xs), "清单空白或重复")
    return xs


def drive(d):
    # Two pulleys, open belt, pitch line geometry, no idler.
    a, p, n = (num(d[k]) for k in ("中心距", "节距", "输入转速"))
    z, w = count(d["主齿"]), count(d["从齿"])
    r, s = p*z/(2*m.pi), p*w/(2*m.pi)
    require(a > r+s, "节圆相交")
    angle = m.asin(abs(s-r)/a)
    length = 2*m.sqrt(a*a-(s-r)**2)+m.pi*(s+r)+2*abs(s-r)*angle
    equal(length, count(d["带齿"])*p, "节线带长超差", num(d["带长允差"], 0, True))
    return {"主动节径": 2*r, "从动节径": 2*s, "输出转速": n*z/w,
            "带长": length, "小轮包角": 180-2*m.degrees(angle)}


def step(d):
    r = num(d["主半径"])
    equal(r, num(d["从半径"]), "曲柄不等长")
    equal(num(d["轴距"]), num(d["梁铰距"]), "平行四边形不闭合")
    equal(num(d["相位差"], -m.inf) % 360, 0, "曲柄不同相")
    h = num(d["交接高"], -m.inf)
    require(abs(h) < r, "无有效交接弦")
    span = 2*m.sqrt(r*r-h*h)
    equal(span, num(d["工位距"]), "交接步距不符", num(d["步距允差"], 0, True))
    require(r-h > num(d["抬升需求"], 0, True) and
            r+h > num(d["回程需求"], 0, True), "抬升或回程余量不足")
    # Clearance at specified abscissae, relative to the transfer plane.
    for x, top, bottom in d.get("断面", []):
        require(abs(num(x, -m.inf)) <= r, "断面超界")
        y = m.sqrt(r*r-x*x)
        require(y-h > num(top, -m.inf) and y+h > num(bottom, -m.inf),
                f"断面净距不足 x={x}")
    omega = num(d["转速"])*m.pi/30
    return {"步距": span, "抬升": r-h, "下沉": r+h, "线速度": omega*r,
            "加速度": omega**2*r, "转速": d["转速"]}


def flow(d):
    travel = num(d["行程"])-num(d["空程"], 0, True)
    equal(travel, num(d["移距"]), "扣除空程后移距不符")
    cycle = num(d["动作秒"])+num(d["等待秒"], 0, True)
    return {"有效移距": travel, "周期": cycle, "每分件数": count(d["每周期件数"])*60/cycle}


def continuous(d):
    # Constant surface speed, uniform spacing, optional measured slip.
    slip = num(d["滑差"], 0, True)
    require(slip < 1, "滑差越界")
    require(("直径" in d) != ("链节距" in d), "选择辊筒或链轮")
    per_rev = m.pi*num(d["直径"]) if "直径" in d else num(d["链节距"])*count(d["齿数"])
    speed = per_rev*num(d["转速"])*(1-slip)/60
    pitch = num(d["中心距"])
    require(pitch >= num(d["件长"]), "工件重叠")
    return {"线速": speed, "每分件数": 60*speed/pitch}


def wiring(d):
    for key in ("设计网络", "实接网络"):
        nets = d[key]
        require(isinstance(nets, dict) and nets, "空网络")
        labels(list(nets))
        for terminals in nets.values():
            require(len(labels(terminals)) >= 2, "孤立端子")
        labels([t for terms in nets.values() for t in terms])
    require({k:set(v) for k,v in d["设计网络"].items()} ==
            {k:set(v) for k,v in d["实接网络"].items()}, "线号或端子连接不符")
    return {"网络数": len(nets), "端子数": sum(map(len, nets.values()))}


def control(d):
    pins, limits = d["分配"], d["容量"]
    require(isinstance(pins, dict) and pins, "无点位")
    for kind in ("I", "Q"):
        count(limits[kind]) if limits[kind] != 0 else equal(limits[kind], 0, "容量")
    seen = set()
    for name, addr in pins.items():
        require(name.strip() and re.fullmatch(r"[IQ](0|[1-9][0-9]*)\.[0-7]", addr), "地址格式")
        require(addr not in seen, "地址重复")
        seen.add(addr)
        require(int(addr[1:-2])*8+int(addr[-1]) < limits[addr[0]], "地址超出连续点数")
    for key in ("接线", "程序"):
        require(d[key] == pins, key+"与分配不符")
    labels(d["端子"])
    labels(d["位号"])
    outputs = {k for k, v in pins.items() if v.startswith("Q")}
    require(isinstance(d["普通线圈"], list) and set(d["普通线圈"]) == outputs and len(d["普通线圈"]) == len(outputs),
            "普通线圈重复或遗漏")
    if "接口" in d:
        require(d["接口"].keys() == pins.keys(), "接口不全")
        for name, pair in d["接口"].items():
            require(len(pair)==2 and pair[0] and pair[0]==pair[1], name+" 接口要求与实配不一致")
    return {"点数": len(pins), **{"地址/"+k: v for k, v in pins.items()}}


def trace(d):
    # Event trace of a single cyclic actuator, sampled at every transition.
    pairs = d["互斥"]
    for pair in pairs:
        require(len(labels(pair)) == 2, "互斥对格式")
    left = False
    done = 0
    last = True
    for i, row in enumerate(d["采样"]):
        home, stop, pulse, active = row
        require(all(type(x) is bool for x in row[:3]) and isinstance(active, list), "采样类型")
        if active:
            labels(active)
        require(i or home, "未从原点开始")
        require(not (stop and active), "停机仍驱动")
        require(not any(set(pair) <= set(active) for pair in pairs), "互锁冲突")
        if stop:
            left = False
        elif last and not home:
            left = True
        rising = home and not last and left
        require(pulse == rising, "原点误触发、漏计或重复计数")
        if rising:
            done += 1
            left = False
        last = home
    require(done == count(d["预期周期"]) and last, "周期未完成")
    return {"完成周期": done}


def power(d):
    v = num(d["速度米每秒"])
    eta = num(d["效率"])
    require(eta <= 1, "效率越界")
    f = num(d["阻力牛"])
    watts = f*v*num(d["工况系数"], 1, True)/eta
    require(num(d["额定瓦"]) >= watts, "稳态功率不足")
    require(num(d["可用启动扭矩"]) >= num(d["需求启动扭矩"]), "同轴启动扭矩不足")
    return {"所需瓦": watts}


MODULES = {"连续输送": continuous, "网络": wiring, "同步带": drive, "步进梁": step, "输送": flow, "电控": control, "循环": trace, "驱动": power}


def calculate(plan):
    cfg = plan["模块"]
    require(cfg and set(cfg) <= MODULES.keys(), "未知或空模块")
    out = {k+"/"+field: value for k, data in cfg.items()
           for field, value in MODULES[k](data).items()}
    require(all(isinstance(v, str) or m.isfinite(v) for v in out.values()), "计算溢出")
    if "同步带" in cfg and "步进梁" in cfg:
        equal(cfg["同步带"]["输入转速"], out["同步带/输出转速"], "曲柄不同速")
        equal(out["步进梁/转速"], out["同步带/输出转速"], "轴速不一致")
    if "输送" in cfg and "步进梁" in cfg:
        equal(out["输送/有效移距"], out["步进梁/步距"], "输送与机构步距不符", cfg["步进梁"]["步距允差"])
        equal(cfg["输送"]["动作秒"], 60/out["步进梁/转速"], "单转时间不符")
    if "电控" in cfg and "循环" in cfg:
        outputs = set(cfg["电控"]["普通线圈"])
        for names in cfg["循环"]["互斥"] + [row[3] for row in cfg["循环"]["采样"]]:
            require(set(names) <= outputs, "动作未映射输出")
    if "同步带" in cfg and "连续输送" in cfg:
        equal(cfg["连续输送"]["转速"], out["同步带/输出转速"], "带轮与输送轴速不符")
    if "驱动" in cfg and "连续输送" in cfg:
        equal(out["连续输送/线速"], cfg["驱动"]["速度米每秒"]*1000, "驱动与输送速度不符")
    return out


def verify(plan, rows):
    out = calculate(plan)
    mapping = plan["联查"]
    require(mapping.keys() == rows.keys(), "联查对象不一致")
    covered = set()
    for obj, keys in mapping.items():
        obs = rows[obj].get("机电复核", {})
        require(set(labels(keys)) == set(obs) <= out.keys(), obj+" 缺机电复核或字段不符")
        covered.update(keys)
        for key in keys:
            actual, source = obs[key]
            require(isinstance(source, str) and source.strip(), obj+" 缺原生位置")
            if isinstance(out[key], str):
                require(actual == out[key], obj+" 地址不符 "+key)
            else:
                equal(actual, out[key], obj+" 回读不符 "+key, 0.0005)
    require(covered == out.keys(), "联查未覆盖全部计算项")


if __name__ == "__main__":
    print(json.dumps(calculate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))),
                     ensure_ascii=False, indent=2, allow_nan=False))
