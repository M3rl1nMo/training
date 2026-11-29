# 自动巡逻节点运行说明（选做）

## 依赖

- Ubuntu 24.04 + ROS 2 Jazzy
- `ros-jazzy-navigation2`
- `ros-jazzy-nav2-bringup`
- `ros-jazzy-nav2-minimal-tb3-sim`
- `ros-jazzy-ros-gz`
- `ros-jazzy-nav2-simple-commander`
- Python 3 与 `PyYAML`（系统已随 ROS 2 安装）

## 构建命令

本巡逻节点为独立 Python 脚本（基于 `rclpy` 与 `nav2_simple_commander`），无需 `colcon build`，直接运行即可。

## 启动命令

先启动 Gazebo 仿真（终端 A）和 Nav2 + RViz（终端 B），并在 RViz 中完成 **2D Pose Estimate** 初始位姿估计；然后在终端 C 运行巡逻节点：

```bash
source /opt/ros/jazzy/setup.bash

# 场景 1：正常巡逻（A -> B -> C）
python3 04-nav2/patrol_node/patrol_node.py \
  --config 04-nav2/config/waypoints.yaml \
  --ros-args -p use_sim_time:=true

# 场景 2：修改点位顺序并增加 D 点（B -> D -> A -> C，不修改源码）
python3 04-nav2/patrol_node/patrol_node.py \
  --config 04-nav2/config/waypoints_modified.yaml \
  --ros-args -p use_sim_time:=true

# 场景 3：不可达点位失败处理（A -> E_unreachable -> B）
python3 04-nav2/patrol_node/patrol_node.py \
  --config 04-nav2/config/waypoints_fail.yaml \
  --ros-args -p use_sim_time:=true
```

## 点位配置与使用方法

点位配置文件存放在 `04-nav2/config/` 目录下，格式如下：

```yaml
frame_id: map
max_retries: 1
if_failure: skip

waypoints:
  - name: A
    x: -0.59
    y: 1.89
    yaw: 0.0
```

- 通过 `--config` 参数指定任意 YAML 文件即可切换巡逻路线，无需修改 `patrol_node.py` 源码。
- 不传 `--config` 时默认读取 `04-nav2/config/waypoints.yaml`。

## 失败处理策略

采用 **有限次重试 + 跳过继续（`max_retries: 1`, `if_failure: skip`）**：
- 单个点位导航失败（`TaskResult.FAILED`）时，最多重试 `max_retries` 次（避免偶发避障波动导致单次失败，同时杜绝无限重试）。
- 若重试后仍失败，则记录该点位为 `FAILED`，跳过它继续巡逻后续点位（也可在 YAML 中将 `if_failure` 设为 `stop` 以在失败后立即中止）。
- 所有点位结束后打印逐点状态汇总；只要存在任一失败或取消点位，明确提示存在失败，绝不误报该点到达或全部巡逻成功。
