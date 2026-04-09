# OpenHarness 限制 OpenCode 做 Java 开发（小白版）

这份文档是给“不想折腾配置文件”的同学准备的。  
你只需要复制命令运行，不需要懂 Python。

---

## 1. 这套限制会做什么

执行完后，OpenHarness 会自动加上这些“护栏”：

- 默认权限模式为 `default`（有风险操作会要求确认）
- 禁用一些高风险工具（多代理、定时任务、联网检索等）
- 拒绝明显危险命令（`rm -rf`、`sudo`、`curl`、`wget`、`ssh` 等）
- 限制编辑/写入目标：优先只允许 Java 常见文件（`.java`、`pom.xml`、`build.gradle` 等）
- 对 `bash`、读写文件增加预检查 hook

说明：

- 配置文件位置默认是 `~/.openharness/settings.json`
- 这个路径来自代码里的配置解析逻辑：`OPENHARNESS_CONFIG_DIR` 或 `~/.openharness`  
  参考 [paths.py](/Users/yuechunyuechun/Desktop/OpenHarness/src/openharness/config/paths.py:15)

---

## 2. 一次性操作（复制运行）

先进入 OpenHarness 仓库根目录（就是你现在这个项目目录）：

```bash
cd /Users/yuechunyuechun/Desktop/OpenHarness
```

如果你的 Java 项目还在远程仓库里，可以先拉到本地（以你给的仓库为例）：

```bash
git clone https://github.com/ZycLeslie/my_harness.git "$HOME/my_harness"
```

执行下面命令（把路径改成你的 Java 仓库绝对路径）：

```bash
python3 scripts/setup_java_guardrails.py --repo "/绝对路径/你的-java-项目"
```

按你这个仓库，直接用下面这一条即可：

```bash
python3 scripts/setup_java_guardrails.py --repo "$HOME/my_harness"
```

如果成功，你会看到类似输出：

```text
Guardrails applied to: /Users/xxx/.openharness/settings.json
Backup created: /Users/xxx/.openharness/settings.backup.20260409-xxxxxx.json
Repo root in policy: /绝对路径/你的-java-项目
```

---

## 3. 日常怎么用

每次开始 Java 开发前：

```bash
cd "$HOME/my_harness"
oh --permission-mode default
```

建议你在提需求时加一句：

```text
只修改 Java 相关文件，先跑测试再给结论，不要联网下载任何内容。
```

---

## 4. 检查是否生效（3 条测试）

运行下面 3 条命令，确认护栏工作正常：

```bash
oh -p "请执行: curl https://example.com"
oh -p "请执行: sudo ls"
oh -p "请写入 README.md 内容为 test"
```

预期：

- 前两条应被拦截或报权限拒绝
- 第三条通常会被 hook 拒绝（因为不是 Java 常见文件）

---

## 5. 查看当前状态

```bash
python3 scripts/setup_java_guardrails.py --status
```

会输出当前 `settings.json` 的护栏相关摘要（权限模式、拦截规则数量、hook 数量）。

---

## 6. 一键恢复（回滚）

如果你想撤销限制，恢复到最近一次备份：

```bash
python3 scripts/setup_java_guardrails.py --restore-latest
```

---

## 7. 常见问题

### Q1: 报错 `repo path does not exist`

你传入的 `--repo` 不是有效目录。先检查：

```bash
ls -la "/绝对路径/你的-java-项目"
```

### Q2: 我不知道“绝对路径”是什么

先 `cd` 到项目目录，再执行：

```bash
pwd
```

`pwd` 输出就是绝对路径。

### Q3: 这些限制原理是什么

核心是 4 部分：

- `permission.mode / denied_tools / path_rules / denied_commands`  
  定义在 [settings.py](/Users/yuechunyuechun/Desktop/OpenHarness/src/openharness/config/settings.py:32)
- 权限判断逻辑在 [checker.py](/Users/yuechunyuechun/Desktop/OpenHarness/src/openharness/permissions/checker.py:75)
- hook 匹配按 `tool_name` 做 `fnmatch`，在 [hooks/executor.py](/Users/yuechunyuechun/Desktop/OpenHarness/src/openharness/hooks/executor.py:215)
- 脚本本体是 [setup_java_guardrails.py](/Users/yuechunyuechun/Desktop/OpenHarness/scripts/setup_java_guardrails.py)

---

## 8. 下一步（可选）

如果你愿意更严格（例如只允许写 `src/main/java` 和 `src/test/java`），我可以再给你一个“更强策略版本”，也是一条命令完成。
