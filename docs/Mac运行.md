# macOS 运行指南

主路线：Apple Silicon macOS + QEMU HVF；统一入口 `MEB-EMU.sh`。当前目标与结果见 [总进度](../总进度.md)。

## 准备与启动

按照根目录 README 安装依赖并准备 8704 运行输入，首次运行按顺序执行：

```sh
./MEB-EMU.sh setup
.venv/bin/python -B tools/configure_macos.py
./MEB-EMU.sh doctor
./MEB-EMU.sh smoke
./MEB-EMU.sh start
./MEB-EMU.sh serve
./MEB-EMU.sh status
```

打开实际命令输出的网址。网页顶部“启动车辆／车辆熄火”控制当前 HVF 域并读回实际信号；原空调按键位于原界面。停止时执行 `./MEB-EMU.sh stop`，等待旧 worker 退出后再启动。

## 输入与地图

基础输入位置见 README。当前 `config/hvf-8704.json` 中的导航路径：

- `firmware_navigation`：`var/inputs/seeds/linux/ufs-vh1-data-session.qcow2`，只读导航系统分区来源。
- `navigation_map`：`var/inputs/derived/navigation/nanjing-1911-complete.ext4`，补齐 WORLD/1100 依赖的完整南京 1911 地图。
- `navigation_data`：`var/hvf/navigation-data.ext4`，会话可写缓存。

`configure_macos.py` 绑定基础输入路径；可选导航字段随实际输入单独配置和核验。

## qcow2 保留规则

启动依赖的 backing 链：

```text
seeds/linux/ufs-vh1-data-session.qcow2
  -> hmi/install-overlay/vm3-vw-install-lun0.qcow2
  -> support/vw-verity-native/overlay-verity/vm3-vw-lun0.qcow2
  -> support/abox-dsp-native/virtual-lun0-dsp/ufs-lun0.raw
```

这些路径均相对于 `var/inputs/`。QNX 和原生 Android 种子也引用原始 UFS。清理前核对运行进程、当前指针、种子元数据和 backing 链；被引用的盘继续保留，操作规则见 [目录结构](目录结构.md)。

## 验收与研究入口

- 历史冷启动结果：[首次运行验证](首次运行验证.md)。
- 本次业务验收：[需求边界](需求边界.md)。
- 导航采集：[导航数据接口](导航数据接口.md)。
- 当前进度与研究结论：[总进度](../总进度.md)。
- 来源、许可及结果解释：[项目说明](../项目说明.md)最后一段。
