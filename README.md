# CodexBandPing · 手环提醒 1.4

Windows 上的 Codex 完成一轮回复后，Android 手机收到局域网通知，手环随之振动。抬腕就能看到项目名、对话标题和短号。个人作品，与 OpenAI、小米无隶属关系。

**[Windows x64 免安装版](https://github.com/overjjjj/CodexBandPing/raw/refs/heads/main/downloads/CodexBandPing-1.4-win-x64.zip)　·　[Android APK](https://github.com/overjjjj/CodexBandPing/raw/refs/heads/main/downloads/BandPing-1.4.apk)　·　[SHA-256 校验值](downloads/SHA256SUMS.txt)**

Windows 版未做代码签名，APK 使用开发者自签证书。可以先审阅源码再自行构建。Windows 下载包解压后运行，无需单独安装 Python。

![电脑端选择要提醒的项目和对话，使用虚构示例数据](docs/desktop.png)

## 第一次使用

1. 手机和电脑接入同一可信局域网。手机安装 APK，打开「手环提醒」，点「开启接收」。允许通知后若仍未启动，再点一次。
2. 电脑解压运行 CodexBandPing.exe。在「设备与配对」里输入手机「显示配对码」下的 16 位码，点「测试并保存配对」。地址可留空。自动发现失败时填手机显示的 wlan0 地址。手机收到「局域网测试成功」即可。
3. 在小米运动健康 → 设备 → 消息通知 → 自定义应用通知中勾选「手环提醒」。如果没有这项，长按**小米运动健康** → 应用信息 → 权限管理 → 其他权限 → 获取应用列表，允许后重新打开列表。该权限会让小米运动健康读取已安装应用列表。
4. **首次默认全部提醒**。建议先点「全部关闭」，再勾选要跟进的项目或对话。保持窗口最小化，在 Codex 桌面端发一条消息，确认手环收到带标题的通知。
5. 需要 Windows 登录自启时，把 EXE 快捷方式放到 Win+R 打开的 shell:startup 目录，在快捷方式目标末尾加空格和 `--startup` 即可配对后最小化启动。关闭窗口将停止监听。手机上允许后台自启动并将省电策略设为无限制，接收开启期间重启后会尝试恢复，点「停止接收」可取消。

## 适用范围及排查

- 实测环境为 Windows 10 x64、Codex 桌面端、小米 14 和小米手环 8 NFC。APK 最低 Android 8。其他设备能否转发普通应用通知需自行验证。没有手环也可以只用手机。
- 当前用户的 Codex 目录默认是 `%USERPROFILE%\.codex`。自定义安装请把 `CODEX_HOME` 设为含 sessions 的目录并重启工具。程序只读本地 sessions/rollout 日志和 state_5.sqlite 索引，依赖其格式，Codex 更新可能影响兼容性。手机 ChatGPT 普通对话不在监听范围内。
- 只处理监听开始后的桌面端正常完成事件，排除内部子代理、审核、自动化和中断。完成表示这一轮回复结束，不代表编译或测试成功。按工作目录末级名称分组，同名目录会合并，日期型临时工作目录归入「独立对话」。短号为对话 ID 末五位。选择即时保存，可分别设置新项目和新对话的默认行为。
- 先用手机的 10 秒测试确认手环转发，再用电脑配对测试确认局域网，最后测试实际 Codex 回复。电脑回执表示手机已处理通知，不能确认手环振动。
- 双方启用自动校时。使用 UDP 41862。网络隔离、VPN、后台省电会影响发现和接收。电脑每分钟检查连接，掉线后约每 10 秒重试。手机失联约 75 秒后开启组播接收。路由器不支持广播或组播时可手填新地址，已配对可留空配对码。待发消息在内存中最多保留约 10 分钟，退出即清空。
- 实机核验过手机更换 DHCP 地址后自动恢复。一次从首次检测离线到再次在线约 19 秒，实际耗时取决于网络和心跳时机。

## 数据范围

本工具的提醒不使用云端中转，无需 OpenAI API Key 或小米手环认证密钥。Codex 自身的网络需求不变。电脑读取新增会话记录，发送的标签包含项目名、截短标题和短号，不发送回复正文。标题可能包含私密信息，会出现在手机锁屏和手环上。请按需选择。

标题通过 AES-GCM 加密，消息使用 HMAC-SHA256 校验，发现包不含标题。配对码请保密。手机端使用应用私有存储，电脑端用当前用户 DPAPI 保存配对。电脑端的配对、筛选和状态记录放在 `%LOCALAPPDATA%\CodexBandPing`。不要上传该目录。清除手机应用数据会重置配对。

## 从源码运行及构建

Windows 端使用带 Tk 的 Python，发布构建在 Python 3.14.3 x64 上完成。在仓库根目录执行以下命令，最后两行仅在需要打包时执行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r windows/requirements.txt
.\.venv\Scripts\python.exe tests/test_bandping.py -v
.\.venv\Scripts\python.exe windows/BandPing.pyw
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --noupx --name CodexBandPing windows/BandPing.pyw
```

安卓端使用 JDK 8、Android SDK Platform 33 和 Build Tools 30.0.3。在 PowerShell 中运行以下命令，传入本机 SDK 和 JDK 的绝对路径。

```powershell
.\android\build.ps1 -Sdk $env:ANDROID_HOME -Jdk $env:JAVA_HOME
```

默认产生未签名 APK。可另传 `-Keystore` 和自己的单密钥 keystore 绝对路径完成签名。自行签名的版本无法直接覆盖不同签名的安装包。仓库不含发布私钥。

欢迎在 [Issues](https://github.com/overjjjj/CodexBandPing/issues) 反馈设备型号、系统版本、复现步骤和三段测试结果。请遮住真实对话名称、配对码及个人信息。
