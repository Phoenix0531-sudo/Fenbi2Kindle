# Fenbi2Kindle

Windows 运行粉笔课堂，Android 4.4 电子墨水浏览器显示政治理论专项练习。用户在 Kindle 点选全部答案，再点提交。电脑逐题在官方客户端定位并点选对应答案，重新截图确认选中状态后才推进。报告和解析均来自本轮粉笔界面。

## 运行

1. 在主屏打开粉笔课堂，进入含政治理论的专项列表或当前政治理论练习，保留登录状态。窗口标准为主屏最大化 1936 × 1056。客户端和 Kindle 连接同一局域网。
2. 在 Windows PowerShell 中进入仓库根目录，使用 Python 3.13 创建环境并启动服务。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item config.example.toml config.toml
.\.venv\Scripts\python -m server.watchdog
```

配置文件填写 PC 与 Kindle 地址。默认使用 192.168.2.36:8080、Kindle 192.168.2.49 以及 PC 回环接口上的多模态网关。已配置的 `config.toml` 可直接复用。Windows 防火墙需要允许 Kindle 连接该端口。服务接入真实账号，测试时保留粉笔窗口，避免同时从电脑操作练习。

3. 在 Kindle 浏览器打开 `http://192.168.2.36:8080/`，点「政治理论」。首次采集需要等待多次模型识别。后续从 SQLite 恢复同一份试卷。进入答题后全部题目已经载入本页。
4. 点选答案后约 800 ms 进入下一题，最后一题停留。点「上一题」可以改答。全部保存后点「提交 N/N」才开始写入粉笔。正确率、逐题结果和陆续就绪的解析可在结果页查看。下一轮先在粉笔返回专项列表，再从 Kindle 点「新一轮」。

## 一轮详细测试

| 步骤 | 操作 | 核对 |
| --- | --- | --- |
| 1 | 选择政治理论，再重开 Kindle 页面 | 总数与粉笔答题卡一致，缓存加载时间、首题文字和四个选项正确 |
| 2 | 连答数题，包含最长题与短选项题 | 选项命中、反色、自动翻页、字号、页底无截断 |
| 3 | 返回上一题并改选，关闭浏览器后重开 | 服务端恢复题号对应答案，粉笔尚未执行批量同步 |
| 4 | 断开 Wi-Fi，选择答案，恢复 Wi-Fi 后重试 | 离线缓冲依序保存，不覆盖较新的答案 |
| 5 | 答齐后核对自己的选项，点提交一次 | 状态显示逐题进度，完成时粉笔答题卡 N/N，交卷提示只确认一次 |
| 6 | 打开粉笔报告与 Kindle 结果 | 比较答对数、用时、每一格 ✓ / ✗，并在手机查看同一练习记录、错题变化 |
| 7 | 逐题打开解析，翻阅长段落 | 考点、A–D 分析、结论与原文一致，上一页、下一页和返回列表可用 |
| 8 | 重开页面，准备下轮练习 | 结果保留，下一轮答案从空开始；连续三轮记录总题数和失败位置 |

同步失败会保留已核验断点，重试先回读官方界面。题数、题干、选项或对错数校验失败会显示错误。旧版 M1 快照保留在数据库，新版会新建整卷会话。

## 开发与排查

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
.\.venv\Scripts\python -m tools.calibrate --total 15
.\.venv\Scripts\python -m tools.replay
.\.venv\Scripts\python -m tools.benchmark_vision data/calibration.png
```

标定工具保存彩色截图并列出格子状态，控件位置集中在 `adapters/uimap/uimap.toml`。`tools.replay` 按时间列出状态和同步断点。`data/` 包含个人练习数据、SQLite 和日志，已加入 Git 忽略规则。

自动化测试使用模拟屏幕和输入，以及真实的临时 SQLite 文件。测试包含跳题失败、识别数量错误、重复请求、同步中断、报告校验、逐题解析。真机账号历史、错题本增量和连续三轮稳定性需要实际作答后核对。
