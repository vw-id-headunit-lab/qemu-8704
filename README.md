# qemu-8704

当前主路线为 Apple Silicon macOS + QEMU HVF，启动入口保留 `MEB-EMU.sh`。

## 代码与运行大文件

Git 保存源码、测试和必要文档。58个运行文件（大型文件及原生组件）单独保存在 `qemu-8704-runtime-20261204.zip`，由维护者上传百度网盘；清单见 `config/runtime-assets.json`。 ZIP大小113910270字节，SHA256为 `1c6df0abc997a86c458a62c3f26d5012ba0c02fb6180a846382253ff0513072a`。原厂8704资源继续使用下方原资源包。

克隆后先从维护者取得运行ZIP，在项目根目录执行：

```sh
./MEB-EMU.sh setup
.venv/bin/python -B tools/runtime_assets.py restore /absolute/path/qemu-8704-runtime-20261204.zip
.venv/bin/python -B tools/runtime_assets.py verify
```

恢复按相对路径和SHA256逐文件校验并保留执行权限。随后执行下面的依赖安装、原厂资源恢复与本机配置步骤。打包和恢复说明见 [代码与资源交付](docs/代码与资源交付.md)。

## 8704 资源下载

- [8704 资源（百度网盘）](https://pan.baidu.com/s/1W6a6TEcS3oD1tUDozOScfw)
- 提取码：`8704`
- 本地打包版本：`qemu-8704-resources-20261125.zip`，16,724,786,584 字节（约 15.6 GiB）。
- 内容：8704 原始资源与运行输入、完整南京 1911 地图、必要 qcow2 种子及 backing 链、HMI 编译依赖和私有触控载体；不含历史会话盘/RAM 副本和个人车辆适配配置。

下载后请核对本地打包版本的 SHA256：

```text
829d843d950c89e3b0c5f29abdf34cfe199f5651d2b38e6d8eb46a01a9c25127
```

## 首次运行

Git 仓库本身不包含 8704 更新包、原厂镜像、原厂 JAR、个人车辆编码或运行快照。8704 运行输入和地图可从上方独立网盘分享获取，也可自行准备有权使用的资源；原始更新包不能直接作为下列镜像使用。

克隆后，在项目根目录执行：

```sh
./MEB-EMU.sh setup
```

使用网盘 ZIP 时，请先只取出恢复脚本和说明，不要直接完整解压：UFS 稀疏镜像的逻辑大小约 115.6 GiB，普通解压可能占满磁盘。在**新克隆且未启动会话**的项目根目录执行（将 `ZIP` 替换为下载文件的绝对路径）：

```sh
ZIP="/absolute/path/qemu-8704-resources-20261125.zip"
shasum -a 256 "$ZIP"
HELPER_DIR="$(mktemp -d)"
unzip -j "$ZIP" restore_resources.py RESOURCE_README.txt -d "$HELPER_DIR"
python3 "$HELPER_DIR/restore_resources.py" "$ZIP" "$PWD"
```

恢复脚本逐文件校验 SHA256、稀疏展开并重定位必要 qcow2 backing 路径，拒绝覆盖已有目标文件。已有输入或正在运行的工作目录不要直接套用。可选地图配置及迁移边界见包内 `RESOURCE_README.txt` 和 [Mac 运行指南](docs/Mac运行.md)。

若不使用网盘 ZIP，请将自行准备的 8704 文件放到以下项目相对位置：

```text
var/inputs/analysis/cpu/ivi/icas3cn-gp-image-euto-v9.ext4
var/inputs/hmi/vw-restored/vw-hmi.ext4
var/inputs/support/vw-verity-native/overlay-verity/lg-custom.ext4
var/inputs/support/abox-dsp-native/virtual-lun0-dsp/ufs-lun0.raw
```

四项分别供 Linux 根文件系统、原 HMI、custom 分区和 Android 原始分区读取使用。更新包是否足够取决于实际包含的分区；按实际分区内容准备所需原始输入。初始化时创建离线模拟车型资源选择（默认 21 位资源键，可用 `--vehicle-type` 指定）。个人车辆适配配置如有需要，由使用者自行准备在被忽略的 `src/hvf_bench/local/`，不随仓库分发。

在新克隆且未启动会话的目录执行：

```sh
.venv/bin/python -B tools/configure_macos.py
./MEB-EMU.sh doctor
./MEB-EMU.sh smoke
./MEB-EMU.sh start
./MEB-EMU.sh serve
./MEB-EMU.sh status
```

初始化脚本仅绑定本机路径、校验模块并创建空白 Android misc 运行盘；缺少输入时退出 2 且不写配置。车辆点火使用网页顶部“启动车辆／车辆熄火”，按钮等待原适配器实际就绪后启用。主画面、触控和点火同属 HVF 域；Linux指令台保留原Linux域，Android指令台与应用屏使用Android HVF域。首次 HMI 启动可能等待约 90 秒后选择默认皮肤。页面地址以 `start` / `serve` 的实际输出为准。使用 `./MEB-EMU.sh stop` 停止当前副本，等旧 worker 退出后再启动。

本机验证记录见 [首次运行验证](docs/首次运行验证.md)，各子目标的当前结果与验收状态见 [总进度](总进度.md)。新机器按本节准备运行输入、macOS 依赖并执行冷启动验证。

当前启动所需的大型载体、内核和 Mesa 运行归档位于上述运行ZIP；小型运行组件保留在Git，可再生的解包缓存不纳入Git。重新构建 QEMU 时，源码准备脚本会从 QEMU 官方获取固定版本，并强制校验锁定的 SHA256；这不是 8704 资源下载。Git克隆不依赖Git LFS，运行组件从独立ZIP恢复。

macOS 日常操作、源码职责和验收边界见 [Mac 运行指南](docs/Mac运行.md)。

第三方许可见 [第三方声明](NOTICE.md)，功能验收范围见 [运行边界](docs/运行边界.md)，项目背景与集中说明见 [项目说明](项目说明.md)。

公开包保留 `src/`、`tools/`、`native/`、`runtime/`、`config/`、`tests/`、`licenses/` 与必要文档；本机输入和输出分别位于 `var/inputs/`、`var/sessions/`。`var/`、`.local/`、`.venv/` 不进入发布包。

## 目录约定

- 根目录保留入口、依赖声明、README、许可证、工程配置、总进度与项目说明；运行、开发、发布及边界说明统一在 `docs/`，见 [目录结构与清理规则](docs/目录结构.md)。
- 私有固件与实车资料放在 `var/inputs/`；根目录的实车导出包及说明已原字节归档到 `var/inputs/packages/car-export-20261124/`，不进入 Git 或发布包。
- 历史参考截图放在 `var/screenshots/`；会话产物放在 `var/hvf/`、`var/sessions/`，不进入 Git。
- 本机已有 `8704/` 是私有更新包提取目录，维持路径不搬动；新输入仍按首次运行约定放入 `var/inputs/`。

## 交流群

微信扫码加入「ID 折腾俱乐部」。图中二维码在 12 月 3 日前有效，过期后需更新。

<img src="https://github.com/user-attachments/assets/cc0acdb7-dab7-4c20-95be-d6cfead08a4c" alt="ID 折腾俱乐部微信群二维码" width="400" />
