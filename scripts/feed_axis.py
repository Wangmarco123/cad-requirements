"""半闭环旋转丝杠方案初算。"""
import math


def calculate(task, drawing, report, feedback, feed, rapid, step, lead, ratio, ms, mass):
    if task not in ("X", "Y", "Z") or not task == drawing == report:
        raise ValueError("轴向缺失或不一致")
    if feedback != "motor_encoder":
        raise ValueError("本模型要求电机编码器反馈")
    for x in (feed, rapid, step, lead, ratio, ms, mass):
        if type(x) not in (float, int) or not math.isfinite(x) or x <= 0:
            raise ValueError("参数应为有限正数")
    if rapid < feed:
        raise ValueError("快移低于工作进给")
    a = rapid / (60 * ms)
    return dict(feed_hz=feed / (60 * step), rapid_hz=rapid / (60 * step),
                screw_rpm=rapid / lead, motor_rpm=rapid * ratio / lead,
                commands_per_motor_rev=lead / (ratio * step),
                acceleration_m_s2=a, inertia_force_N=mass * a)
