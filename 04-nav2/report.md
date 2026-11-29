# Nav2 作业报告

- **姓名**：沈墨林
- **学号**：26308157
- **完成的作业项**：必做 A、B、C、D + 选做（自动巡逻节点）

---

## A. 跑通导航与动态避障观察

### 基础导航

![基础导航](./images/A_1.png)

启动之后需要先点击 `2D Pose Estimate`，是因为里程计只能反映局部相对运动、不知道机器人在整张地图中的绝对位置；人为给定大致的初始位置和朝向后，AMCL 才能把激光雷达观测与静态地图匹配起来并发布 `map → odom` 的 TF 变换，从而得到机器人在全局地图中的坐标。

### 动态放障

![动态放障](./images/A_2.png)

在路径前方放入新障碍物后，激光雷达（`/scan`）实时扫描到了该障碍物表面，并写入 Local Costmap 和 Global Costmap 的障碍物层（静态地图本身并未改变），代价地图随即为新障碍物生成新的高代价与膨胀区域；随后局部控制器实时避障，全局规划器（Planner）周期性重规划出绕过障碍物的新路线，机器人沿新路线绕行。

---

## B. Costmap 膨胀半径对照实验

### 0.35 m

![Global Costmap 膨胀半径 0.35 m](./images/B_0.35.png)

### 0.85 m

![Global Costmap 膨胀半径 0.85 m](./images/B_0.85.png)

### 对照现象与解释

- **代价区域与路径区别**：在代价区域中，`0.85 m` 下的彩色膨胀区域面积明显比 `0.35 m` 更大；在路径选择上，`0.35 m` 下的全局路径更倾向于贴近柱子和墙边走较短路线，而 `0.85 m` 下的路径会更远离障碍物、选择更居中的通道。
- **何时路径几乎不变 / 何时明显外绕**：当起终点位于开阔无障碍区域、连线远离障碍物膨胀区时，增大膨胀半径后路径几乎不变；当路线需要穿过柱间窄通道或贴近墙角拐弯时，障碍物周围高代价区域扩大并相连，路径就会明显向外绕开甚至改走更宽的通道。

---

## C. 关键节点与接口状态验证

### 接口与 Lifecycle 状态截图

![Action 接口与 Lifecycle 状态](./images/C.png)

### 简答

1. **BT Navigator 如何将路径传给 Controller，以及 `/plan` 的作用**：
   BT Navigator 是通过 **Action** 把路径传给 Controller 的（先调用 `/compute_path_to_pose` 从 Planner Server 获取 `nav_msgs/Path`，再将该路径装入 `/follow_path` 的 Goal 发给 Controller Server）。`/plan` 是一个 **Topic（话题）**，由 Planner Server 顺带发布并被 `rviz` 订阅，用于在可视化界面中绘制全局路径和调试观察。
2. **为什么 `ros2 node list` 能看到节点，还要确认 Lifecycle 状态为 `active`**：
   `ros2 node list` 只能说明节点进程已经启动，但并不代表它处于激活工作状态，Lifecycle 节点还可能处于 `unconfigured`、`inactive` 或 `finalized` 等状态。ROS 2 使用 Lifecycle 不仅可以帮助快速定位未激活的故障节点，还能通过 Lifecycle Manager 按顺序完成配置与激活，保证整套导航系统的有序启停与运行安全。

---

## D. 故障排查与 RM 实车仓库初探

### 故障排查思路

**所选场景**：已经发送了目标，但 RViz 中始终不出现全局路径。

排查顺序如下：
1. **检查 RViz 显示与订阅关系**：在 RViz 左侧确认 `Path` 已勾选且 Topic 为 `/plan`，并用 `ros2 node info /rviz` 确认 RViz 已正常订阅 `/plan`。
2. **检查 `/plan` 话题连接与实际输出**：用 `ros2 topic info /plan -v` 检查发布/订阅关系，再用 `ros2 topic echo /plan --field header --once` 确认发送目标后是否真正有路径消息发出。
3. **检查上游节点状态与 Action 链路**：用 `ros2 lifecycle get /planner_server`（及 `/bt_navigator`）确认节点处于 `active [3]`，并用 `ros2 action info /compute_path_to_pose`、`ros2 action info /navigate_to_pose` 及终端日志检查规划请求是否被接收或报错。
4. **检查定位与 Global Costmap**：确认已完成 `2D Pose Estimate`（用 `ros2 run tf2_ros tf2_echo map base_link` 验证 TF 正常），并在 RViz 中检查目标点是否落在 Global Costmap 的不可达区域。

### Nav2 配置路径与插件对照

- **配置文件仓库路径**：`pb2025_nav_bringup/config/simulation/nav2_params.yaml`
- **插件对照**：

| 模块（Server） | 插件 ID | 北极熊 `pb2025_sentry_nav` 插件名 | 本课 Jazzy 默认插件名 |
| --- | --- | --- | --- |
| `planner_server` | `GridBased` | `nav2_theta_star_planner/ThetaStarPlanner` | `nav2_navfn_planner::NavfnPlanner` |
| `controller_server` | `FollowPath` | `pb_omni_pid_pursuit_controller::OmniPidPursuitController` | `nav2_mppi_controller::MPPIController` |

- **差异说明**：
  - Planner 换成了 **Theta\***（`ThetaStarPlanner`），支持任意角度连线，相比传统网格搜索生成的全局路径更直、折线更少；
  - Controller 换成了战队自研的 **`OmniPidPursuitController`**（全向底盘 PID + 纯跟踪控制器，且 `yaw_goal_tolerance: 6.28` 不限制车体到达朝向），用于适配 RM 哨兵的全向移动底盘，而本课默认配置面向差速驱动的 TurtleBot3。

---

## 选做：自动巡逻节点

### 失败处理策略

- 节点源码见 [patrol_node/patrol_node.py](./patrol_node/patrol_node.py)，运行说明见 [patrol_node/README.md](./patrol_node/README.md)，点位配置见 `config/waypoints*.yaml`。
- 采用 **有限次重试 + 跳过继续（`max_retries: 1`，`if_failure: skip`）**：
  - 单个目标点返回 `TaskResult.FAILED` 时，最多重试 1 次，以应对偶发局部避障失败并避免无限重试；
  - 重试后仍失败则明确打印该点位 `FAILED`，跳过它继续执行后续点位（也可在 YAML 中改为 `if_failure: stop` 以立即中止）；
  - 所有点位执行完毕后打印逐点结果汇总，只要存在失败或取消点位，明确提示巡逻未全部成功，绝不误报该点到达或全部巡逻成功。

### 验收录屏

- 正常巡逻：<https://github.com/M3rl1nMo/training/issues/1#issue-6680190689>
- 修改点位：<https://github.com/M3rl1nMo/training/issues/2#issue-6680205373>
- 失败处理：<https://github.com/M3rl1nMo/training/issues/3#issue-6680217192>
