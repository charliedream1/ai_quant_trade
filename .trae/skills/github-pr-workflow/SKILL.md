---
name: github-pr-workflow
description: "Triage and safely merge GitHub PRs: fetch status/diff/CI, detect conflicts, validate locally, squash-merge, verify and clean branches. Invoke when user asks 检查/分析/处理/合入 PR or handle pull requests."
category: devops
---

# GitHub PR 巡检与安全合入流程

把「查询 PR → 冲突/CI/改动核查 → 本地或链接验证 → 合并 → 合并后复核 → 分支清理」
这套流程标准化。默认面向 `charliedream1/ai_quant_trade`，但所有 owner/repo 均从
`git remote` 自动解析，可复用于任意 GitHub 仓库。

## 铁律

1. **不打印、不写死、不提交任何 token**；鉴权信息只在进程内使用。
2. **不向 master 直接 force push、不 amend 已推送的提交**；合并走 GitHub PR merge API。
3. 合并前必须看过每个 PR 的实际 diff；外部 fork PR 额外审查是否有可疑代码。
4. 含独有提交（`ahead_by > 0` 且 PR 已关闭未合入）的分支，**先问用户再删**。
5. 批量合并时逐个进行，任一 PR 返回 `merged != true` 立即停止并报告，不强行重试。
6. 工作区不干净或处在陌生 agent 分支时，先 `git status` 摸清状态，不要盲目 `reset --hard`。

## 鉴权发现顺序

辅助脚本 `pr_tool.py` 已自动实现；手工 curl 时按同样顺序取 token：

1. `gh auth token`（若 gh 已安装且已登录）
2. 环境变量 `GITHUB_TOKEN` / `GH_TOKEN`
3. 沙箱凭据文件 `/run/shared/git/credentials` 中 `github.com` 行（格式
   `https://<user>:<token>@github.com`），**只读取，不回显**

无 token 时公开仓库的读接口仍可用（限速 60 次/小时），合并等写操作必须有 token。

## 标准流程

### 1. 同步仓库状态

```bash
git fetch origin master --prune
git status --short
git log --oneline -3
```

确认当前 HEAD 与 `origin/master` 的关系（落后/独有提交数），再决定是在 master、
agent 分支还是新建分支上操作。

### 2. 列出并逐个读取 open PR

```bash
# 列表
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://api.github.com/repos/$OWNER/$REPO/pulls?state=open&per_page=100" \
| jq -r '.[] | "#\(.number)\t\(.user.login)\t\(.title)\t[\(.head.ref)]\tmergeable=\(.mergeable)\t\(.mergeable_state)"'

# 详情（mergeable 首次常为 null，sleep 2~3 秒后重新 GET 触发计算）
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://api.github.com/repos/$OWNER/$REPO/pulls/$N" | jq .

# 改动文件
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://api.github.com/repos/$OWNER/$REPO/pulls/$N/files?per_page=100" \
| jq -r '.[] | "\(.status)\t+\(.additions)/-\(.deletions)\t\(.filename)"'

# 完整 diff
curl -s -H "Accept: application/vnd.github.v3.diff" \
  -H "Authorization: Bearer $TOKEN" \
  "https://api.github.com/repos/$OWNER/$REPO/pulls/$N"
```

`mergeable_state` 含义：

| 值 | 含义 | 处理 |
|----|------|------|
| `clean` / `has_hooks` | 可合并 | 正常流程 |
| `unstable` | 可合并，但有检查未成功（fork PR 的 Actions 常显示 `action_required`，属等待维护者批准，**不是失败**） | 人工判断检查性质 |
| `blocked` | 分支保护要求未满足（如必需 review/CI） | 不要强推，按保护规则走 |
| `dirty` | **有冲突** | 本地/在 PR 分支解决冲突后再合 |
| `unknown` / `null` | GitHub 尚未算完 | 等待后重查 |

### 3. 冲突核查（API + 本地双保险）

```bash
git fetch origin "refs/pull/$N/head:refs/pr/$N"
# 三方合并树检查，输出含 CONFLICT 即冲突
git merge-tree "$(git merge-base origin/master pr/$N)" origin/master "pr/$N" | grep -q CONFLICT \
  && echo "PR #$N 有冲突" || echo "PR #$N 无冲突"
```

批量 PR 改同一文件时，本地按计划顺序在临时分支试合：

```bash
git checkout -q -B pr-dryrun origin/master
for n in 54 55 56; do
  git merge --no-edit "pr/$n" -m "dryrun $n" || { echo "PR $n 冲突"; git merge --abort; break; }
done
git checkout -   # 回到原分支后 git branch -D pr-dryrun
```

### 4. 按 PR 类型做验证（合并前的关键步骤）

#### A. Dependabot 依赖 PR

1. 确认 diff **只改 requirements 文件**，记录版本变化方向（`==` 锁定 / `>=` 下限）。
2. 查上游依赖声明，确认新版本落在相关框架的兼容区间：
   ```bash
   curl -s https://pypi.org/pypi/stable-baselines3/2.9.0/json \
     | jq -r '.info.requires_dist[]' | grep -i gymnasium
   ```
3. 干净 venv 真实安装 + 跑该子项目测试：
   ```bash
   python3 -m venv /tmp/prcheck && /tmp/prcheck/bin/pip install -U pip
   /tmp/prcheck/bin/pip install -r <子项目>/requirements.txt
   cd <子项目> && /tmp/prcheck/bin/python -m pytest tests/ -q
   ```
   - 沙箱 Python 版本可能很新（如 3.14），部分包暂无 wheel；重型包（torch）
     可用 `--index-url https://download.pytorch.org/whl/cpu` 装 CPU 版。
   - 测试缺失时做最小冒烟：import 版本号 + 调用代码实际使用的 API（如
     gymnasium 的 `spaces.Box` / reset 二元组 / step 五元组）。
4. 可选漏洞审计：`pip-audit -r <requirements.txt> --no-deps`。

#### B. 文档 / 链接修复 PR

- 对被替换的 URL 做 HTTP 实测：旧链接应 `404`、新链接应 `200`：
  ```bash
  curl -s -o /dev/null -w "%{http_code}\n" "<url>"
  ```
- `grep` 旧路径确认无遗漏；注意区分**失效链接**（要修）与**历史叙述、图片 alt、
  changelog、规划文档中的旧名**（历史记录，不改）。
- 核对新路径在当前 master 的目录树中真实存在。

#### C. 代码 / 安全修复 PR

- 本地预审三件套（对齐 `.github/workflows/codeql.yml` 的实际扫描范围与 `paths-ignore`）：
  ```bash
  bandit -r <scan_dirs> -f json -o /tmp/bandit.json
  semgrep scan --config p/python --config p/security-audit --metrics=off <scan_dirs>
  pip-audit -r <requirements.txt> --no-deps
  ```
- 跑相关单元测试与端到端脚本；修复类改动要验证「修复前告警复现 → 修复后清零」。

#### D. 外部 fork PR

- 审查全部改动文件与 diff，确认没有夹带可疑脚本、curl 外发、混淆代码。
- check suite 为 `action_required` 时，在 GitHub 网页批准 Actions 运行，或按上述本地验证兜底。
- 合并后可在 PR 留一条感谢评论（可选，首个贡献者体验更好）。

### 5. 执行合并

先确认仓库允许的合并方式（`GET /repos/$OWNER/$REPO` 的
`allow_squash_merge / allow_merge_commit / allow_rebase_merge`）。本仓库统一用 **squash**：

```bash
curl -s -X PUT \
  -H "Authorization: Bearer $TOKEN" \
  -H "Accept: application/vnd.github+json" \
  "https://api.github.com/repos/$OWNER/$REPO/pulls/$N/merge" \
  -d '{"merge_method":"squash"}' \
| jq -r 'if .merged then "OK \(.sha)" else "FAIL: \(.message)" end'
```

批量顺序：**低风险补丁/文档 → minor 依赖 → 大版本跳跃**；同一文件的多个 PR
注意合并后行内容变化，每个之间 `sleep 2~3` 并重查状态。

### 6. 合并后复核

```bash
git fetch origin master
# 工作区干净且在 agent 分支时可对齐；在 master 上优先 git pull --ff-only
git reset --hard origin/master
git log --oneline -8
```

- 逐一 `grep` 被改文件的最终内容，确认多个 PR 合并后版本号/配置都正确。
- `GET /pulls?state=open` 确认 open PR 数符合预期（通常归零）。
- 查 master 新 HEAD 的 check-runs：
  `GET /repos/$OWNER/$REPO/commits/$SHA/check-runs`。
- 临时 venv、`pr/*` 引用、`pr-dryrun` 分支等本地中间物及时清理。

### 7. 远端分支清理

- **fork PR 的分支在贡献者仓库中，我方无需也无法删除**，合并后 GitHub 自动标记。
- 同仓库分支优先用辅助脚本（会同时检查 compare 与关联 PR 状态）：
  ```bash
  python3 .trae/skills/github-pr-workflow/pr_tool.py delete-branch "$BRANCH"        # 预演
  python3 .trae/skills/github-pr-workflow/pr_tool.py delete-branch "$BRANCH" --yes  # 执行
  ```
- **squash/rebase 合并的 SHA 与原分支不同**，compare API 常显示 `ahead_by > 0`，
  这是正常现象，不能仅凭 ahead 判定「含独有提交」。权威依据是该分支关联 PR 的
  `merged_at`：PR 已合并即可安全删分支；无关联 PR 且 `ahead_by > 0` 才需要人工确认。
- 手工等价命令：
  ```bash
  # 1) compare 参考
  curl -s -H "Authorization: Bearer $TOKEN" \
    "https://api.github.com/repos/$OWNER/$REPO/compare/master...$BRANCH" \
  | jq '{status, ahead_by, behind_by}'
  # 2) 关联 PR 状态（state=all&head=OWNER:BRANCH，看 merged_at）
  curl -s -H "Authorization: Bearer $TOKEN" \
    "https://api.github.com/repos/$OWNER/$REPO/pulls?state=all&head=$OWNER:$BRANCH" \
  | jq -r '.[] | "#\(.number) \(.state) merged=\(.merged_at)"'
  # 3) 确认后删除（204 = 已删）
  curl -s -o /dev/null -w "%{http_code}\n" -X DELETE \
    -H "Authorization: Bearer $TOKEN" \
    "https://api.github.com/repos/$OWNER/$REPO/git/refs/heads/$BRANCH"
  git fetch origin --prune
  ```

## Dependabot 行为备忘（避免误判为「异常」）

- 配置文件：`.github/dependabot.yml`，声明各子目录 ecosystem、schedule、group、limit。
- **向 master push 依赖清单变更会立即触发 Dependabot 重扫**（不止 schedule 时间），
  因此合并一批依赖 PR 后可能立刻冒出后续 PR，属正常链式更新，追平后即安静。
- 安全更新（security updates）不受 `schedule.interval` 限制，仍会即时发出。
- `open-pull-requests-limit: 0` 的 ecosystem 只做安全提醒、不发版本 PR。
- 被更新的 PR 取代的旧 PR 会由 Dependabot 自动关闭（如 #65 → #66）。

## 一键辅助脚本

同目录 `pr_tool.py`（仅 Python 标准库）封装只读查询与带保护的合并/删分支：

```bash
python3 .trae/skills/github-pr-workflow/pr_tool.py list
python3 .trae/skills/github-pr-workflow/pr_tool.py wait 74
python3 .trae/skills/github-pr-workflow/pr_tool.py show 74
python3 .trae/skills/github-pr-workflow/pr_tool.py diff 74
python3 .trae/skills/github-pr-workflow/pr_tool.py merge 74            # 预演，不真正合并
python3 .trae/skills/github-pr-workflow/pr_tool.py merge 74 --yes      # 真正 squash 合并
python3 .trae/skills/github-pr-workflow/pr_tool.py delete-branch NAME # ahead>0 会拒绝
```

## 完成验收清单

- [ ] 所有 open PR 已分类，每个都有明确处置（已合并 / 已关闭 / 待用户决策）
- [ ] 每个合并的 PR 留有验证记录（测试通过、HTTP 实测或冒烟结果）
- [ ] 合并后已同步 master 并 `grep` 核对文件最终内容
- [ ] open PR 数量与预期一致，master CI 无新增失败
- [ ] 未删除任何含独有提交的分支；本地临时分支/venv 已清理
- [ ] 输出与提交中不含 token
