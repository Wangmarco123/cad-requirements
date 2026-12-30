"""Supporting horizontal conveyor component checks; dimensions mm, loads N."""
import math as m


def parts(d, out):
    from conveyor import values, num, need, count
    if "平键" in d:
        key = d["平键"]
        dia, width, height, length, shear, crush = values(
            key, "轴径 键宽 有效接触高 有效长度 许用剪应力 许用挤压应力")
        force = 2000*out["工作转矩"]*d["工况系数"]/dia
        tau, pressure = force/(width*length), force/(height*length)
        need(tau <= shear and pressure <= crush, "工作轴键剪切或挤压超限")
        out.update({"键剪应力": tau, "键挤压应力": pressure, "键位轴径": dia})
    if "轴承" in d:
        supports = d["轴承"]
        need(set(supports) == {"左", "右"}, "须逐端验算")
        for end, spec in supports.items():
            dynamic, equiv, hours = values(spec, "额定动载荷 当量动载荷 要求小时")
            e = {"球":3, "滚子":10/3}[spec["类型"]]
            radial = m.hypot(*out[end+"反力"])
            need(equiv >= radial*num(spec["最小径向系数"]), "当量载荷与支反力不符")
            life = (dynamic/equiv)**e*1e6/(60*out["工作转速"])
            need(life >= hours, end+"轴承基本额定寿命不足")
            out[end+"轴承寿命"] = life
    if "张紧座" in d:
        screw = d["张紧座"]
        length, diameter, margin, lead = values(screw, "长孔全长 螺栓直径 单端储备 导程")
        travel = length-diameter-2*margin
        required = d["行程"] if d["设备"] == "带式" else d["链"]["调整量"]
        need(travel >= required and num(screw["可用螺纹"]) >= required, "滑座或螺杆行程不足")
        out.update({"滑座可用行程": travel, "调整圈数": required/lead})
    if "机架" in d:
        frame = d["机架"]
        span, q, moment, modulus, section, stress, sag = values(
            frame, "支腿跨距 均布线载 惯性矩 弹性模量 截面模量 许用应力 许用挠度")
        sigma = q*span**2/(8*section)
        flex = 5*q*span**4/(384*modulus*moment)
        need(sigma <= stress and flex <= sag, "简支纵梁强度或挠度")
        out.update({"机架应力":sigma, "机架挠度":flex, "支腿跨距":span})
    if "辊列复核" in d:
        r = d["辊列复核"]
        need(d["设备"] == "滚筒链", "辊列适用对象错误")
        start, end = values(r, "首端边距 末端边距")
        out["机架长度"] = start+end+out["首末辊距"]
        need(count(r["实测辊数"]) == out["辊数"] and
             abs(num(r["实测长度"])-out["机架长度"]) <= num(r["允许偏差"],True), "辊列数量或长度不符")
    if "回程" in d:
        need(d["设备"] == "带式", "回程托辊适用对象错误")
        pitch, weight, tension, limit = values(d["回程"], "间距 线重 最小张力 允许垂度比")
        ratio = pitch*weight/(8000*tension)
        need(ratio <= limit < 1, "回程带垂度超限")
        out["回程垂度比"] = ratio
    return out
