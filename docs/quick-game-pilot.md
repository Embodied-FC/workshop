# Arena 快速比赛策略镜像 · 协议 1

Workshop 的球队可以提供 `image`，让 Arena 在本地快速比赛的红方运行该策略。此协议面向使用 Arena 运控技能的 2 对 2 软件比赛。League 的 T2 虚拟硬件机器人镜像使用另外的协议。

1. 将球队源码推到公开 GitHub 仓库，记下代码提交 A 的完整 40 位小写 SHA。使用 A 构建镜像，将 HTTPS 仓库地址（不带 `.git`）和 A 的 SHA 填入下列 OCI 标签。
2. 把 Linux 镜像发布到公开的 GHCR 仓库，支持使用者的架构（建议同时提供 `linux/amd64` 与 `linux/arm64`）。把 `ghcr.io/owner/team@sha256:<64 位十六进制摘要>` 填入 Workshop 团队资产的 `image`。在同一资产中，将代码提交 A 的 SHA 填入 `imageRevision`；提交资产声明后得到提交 B，使用 B 的 SHA 作为 Workshop 索引的 `revision`。目录的 `revision` 固定资产清单，`imageRevision` 固定构建镜像使用的源码。
3. 在 Arena 主菜单打开 **Workshop 对手**，选球队，核对来源仓库、镜像源码 SHA 和镜像 digest，再点击 **确认并加载镜像**。红方两席都握手成功后，返回主菜单进入快速比赛。

镜像需要声明三个标签：

```dockerfile
ARG REPOSITORY
ARG REVISION
LABEL org.opencontainers.image.source="$REPOSITORY" \
      org.opencontainers.image.revision="$REVISION" \
      org.embodied-fc.arena.pilot-protocol="1"
```

来自镜像的标签是作者提供的声明，Arena 会检查来源标签与目录的 `repository` 一致，并检查镜像版本标签等于 `imageRevision`。固定的镜像摘要用于选择确切的镜像内容。镜像需要能以 UID/GID `65534:65534` 启动，无网络、只读根文件系统、无挂载，不得声明 Docker `VOLUME`。每席上限为 0.5 CPU、256 MiB 内存、32 个进程。载入模型的依赖及数据应在镜像构建时准备好。

## 标准输入与标准输出

Arena 为每个红方席位启动一个独立容器。每条消息为一行 UTF-8 JSON；每次回复需及时 flush。标准输出仅用于协议。Arena 不向镜像分享目录凭据、其他席位观测或裁判数据。该模式暂无队内通信；可根据 `roster` 和各席本机观测分配角色。

Arena 首先发送 `hello`。下列 `capabilities` 只示意部分字段，实机消息提供该席技能、速度限制与可用传感器等：

```json
{"type":"hello","protocol":1,"context":{"seat":"red_1","team_id":2,"roster":{"red_1":1,"red_2":2},"pitch":"stadium","robot_family":"t2","half_length":11.0,"half_width":7.0,"goal_width":2.6},"capabilities":{"skills":{"walk":{"params":{"vx":"forward velocity, m/s"}}}}}
```

容器须在 15 秒内回复：

```json
{"type":"ready","protocol":1}
```

进入可行动状态后，Arena 约以每秒十次的上限发送该席 `observation`，附最近技能 `receipt`（如无则为 `null`）。观测含本席坐标与朝向、可见球、球员、比赛阶段、现场比分和比赛代次。坐标说明：`self` 的本机位置及朝向使用场地坐标，球的 `x`,`y` 使用本机前向/左向坐标。遮挡时 `ball.visible` 为 `false`，位置可能为 `null`。每轮使用当前 `id` 回复一次：

```json
{"type":"decision","id":1,"command":{"skill":"walk","params":{"vx":0.4,"vy":0,"vtheta":0},"timeout_s":0.3}}
```

无新动作时发送 `{"type":"decision","id":1,"command":null}`。所有回复需为完整换行，长度上限 8192 字节。支持 `hello` 中列出的技能及参数；数值须有限，`dribble.stop` 可以是布尔值，`get_up.trigger` 可用 `auto` 或 `manual`。`timeout_s` 可省略或为 `(0,30]` 范围的秒数。Arena 生成技能指令序号，并丢弃代次变化前或已超过 0.25 仿真秒的回复。若容器持续两秒未回复、退出、或输出非法协议，Arena 停止红方两席并提示对手断线。重新开球和换边应通过观察比赛代次和状态来处理。

`fixture/` 含最小的前进策略；它只用于验证协议。把下面命令中的仓库、SHA 与镜像名替换成你自己的值，再由发布者在本地明确执行镜像发布：

```bash
docker buildx build --platform linux/amd64,linux/arm64 \
  --build-arg REPOSITORY=https://github.com/owner/team \
  --build-arg REVISION=<代码提交A的SHA> \
  --tag ghcr.io/owner/team:1.0.0 --push fixture
```

Arena 可使用 `EFC_WORKSHOP_CATALOG=/absolute/path/catalog.json` 读取本机生成的目录，用于测试发布前的目录改动。策略镜像仍需使用固定 digest 及匹配的标签。
