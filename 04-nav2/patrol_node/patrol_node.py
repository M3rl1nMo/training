#!/usr/bin/env python3
"""Nav2 自动巡逻节点：从 YAML 读取巡逻点位，依次执行导航并处理失败情况。"""

import argparse
import math
import sys
import time
from pathlib import Path

import rclpy
import yaml
from geometry_msgs.msg import PoseStamped
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult


def build_pose(navigator: BasicNavigator, frame_id: str, x: float, y: float, yaw: float) -> PoseStamped:
    """将平面坐标 (x, y, yaw) 封装为 PoseStamped。"""
    pose = PoseStamped()
    pose.header.frame_id = frame_id
    pose.header.stamp = navigator.get_clock().now().to_msg()
    pose.pose.position.x = float(x)
    pose.pose.position.y = float(y)
    pose.pose.position.z = 0.0
    pose.pose.orientation.x = 0.0
    pose.pose.orientation.y = 0.0
    pose.pose.orientation.z = math.sin(float(yaw) / 2.0)
    pose.pose.orientation.w = math.cos(float(yaw) / 2.0)
    return pose


def navigate_to_waypoint(navigator: BasicNavigator, frame_id: str, wp: dict) -> TaskResult:
    """发送单个目标点并等待 Nav2 返回明确结果（SUCCEEDED / FAILED / CANCELED）。"""
    name = wp["name"]
    x = float(wp["x"])
    y = float(wp["y"])
    yaw = float(wp.get("yaw") or 0.0)

    pose = build_pose(navigator, frame_id, x, y, yaw)
    navigator.get_logger().info(f"发送目标 [{name}]: x={x:.2f}, y={y:.2f}, yaw={yaw:.2f}")

    accepted = navigator.goToPose(pose)
    if not accepted:
        navigator.get_logger().error(f"目标 [{name}] 被 Nav2 拒绝")
        return TaskResult.FAILED

    last_log = 0.0
    while not navigator.isTaskComplete():
        feedback = navigator.getFeedback()
        now = time.monotonic()
        if feedback is not None and (now - last_log) >= 2.0:
            navigator.get_logger().info(
                f"[{name}] 执行中 - 剩余距离: {feedback.distance_remaining:.2f} m, "
                f"恢复次数: {feedback.number_of_recoveries}"
            )
            last_log = now

    return navigator.getResult()


def main():
    default_cfg = Path(__file__).resolve().parent.parent / "config" / "waypoints.yaml"
    parser = argparse.ArgumentParser(description="Nav2 自动巡逻节点")
    parser.add_argument("--config", type=str, default=str(default_cfg), help="巡逻点位 YAML 路径")
    args, _ = parser.parse_known_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    frame_id = cfg.get("frame_id", "map")
    max_retries = int(cfg.get("max_retries", 1))
    if_failure = cfg.get("if_failure", cfg.get("on_failure", "skip"))
    waypoints = cfg["waypoints"]

    rclpy.init(args=sys.argv)
    navigator = BasicNavigator(node_name="patrol_node")

    summary = []
    aborted_early = False

    try:
        navigator.get_logger().info(
            f"加载配置: {args.config} | 点位数: {len(waypoints)} | "
            f"最大重试: {max_retries} | 失败策略: {if_failure}"
        )
        # 传 localizer='robot_localization' 仅等待 bt_navigator 激活，
        # 避免 BasicNavigator 默认向 /initialpose 发送 (0, 0, 0) 覆盖 RViz 里已设好的 2D Pose Estimate
        navigator.waitUntilNav2Active(localizer="robot_localization")

        for wp in waypoints:
            name = wp["name"]
            result = TaskResult.UNKNOWN

            for attempt in range(max_retries + 1):
                if attempt > 0:
                    navigator.get_logger().warn(f"点位 [{name}] 第 {attempt}/{max_retries} 次重试...")

                result = navigate_to_waypoint(navigator, frame_id, wp)

                if result == TaskResult.SUCCEEDED:
                    navigator.get_logger().info(f"点位 [{name}] 结果: SUCCEEDED（已到达）")
                    break
                elif result == TaskResult.CANCELED:
                    navigator.get_logger().warn(f"点位 [{name}] 结果: CANCELED（任务被取消）")
                    break
                else:
                    navigator.get_logger().error(f"点位 [{name}] 结果: FAILED（导航失败）")

            summary.append((name, result))

            if result == TaskResult.CANCELED:
                aborted_early = True
                break

            if result != TaskResult.SUCCEEDED:
                if if_failure == "stop":
                    navigator.get_logger().error(f"点位 [{name}] 失败且策略为 stop，中止后续巡逻")
                    aborted_early = True
                    break
                else:
                    navigator.get_logger().warn(f"点位 [{name}] 失败且策略为 skip，跳过并继续下一个点")

        navigator.get_logger().info("========== 巡逻结果汇总 ==========")
        succeeded_count = 0
        for name, res in summary:
            navigator.get_logger().info(f"  - [{name}]: {res.name}")
            if res == TaskResult.SUCCEEDED:
                succeeded_count += 1

        if not aborted_early and succeeded_count == len(waypoints):
            navigator.get_logger().info(f"巡逻全部成功 ({succeeded_count}/{len(waypoints)})")
        else:
            navigator.get_logger().warn(
                f"巡逻结束，存在失败或未完成点位（成功 {succeeded_count}/{len(waypoints)}）"
            )

    except KeyboardInterrupt:
        navigator.get_logger().warn("收到 Ctrl+C 中断，正在取消当前导航任务...")
        navigator.cancelTask()
    finally:
        navigator.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
