# M3.1 · 本机 RP 测试端

这里的 Cucumber 驱动只处理四个公开开发事件。采集阶段用 SDK 2.0.2 的同步上报，验证阶段用独立普通成员逐项 GET。仅测试端需要 MCS。调查进程只配置普通读者，禁止把下述实验目录挂载给它。所有目录、密钥、原次定位和完整响应留在仓库外。

## 准备

实测 macOS arm64，Ruby 3.4.2，Bundler 2.6.6，Cucumber 12.0.1。锁文件针对这台机器。用本机已验证的 reportportal-cucumber-ruby 2.0.2 包与依赖缓存。在本目录执行下列命令。

```sh
set -eu
umask 077
export PATH="/opt/homebrew/opt/ruby@3.4/bin:$PATH"
bundle check || BUNDLE_FROZEN=true bundle install --local
RP_ENABLED=false bundle exec cucumber --no-profile --publish-quiet --dry-run --format progress
```

新实验使用一个全新、空白的本地实例。实测 ReportPortal 26.0.7，API 5.15.6，UAT 5.15.2，Jobs 5.15.3，PostgreSQL 18.6。下列命令要求先设置 `RP_COMPOSE_SOURCE` 指向本机含 26.0.7 配置的 SDK 检出，设置 `RP_ARM_IMAGES` 指向该版离线 ARM 镜像目录。原有实例和数据卷保持原样。首次用 amd64 的 RabbitMQ 4.4.0 发生 prim_tty 启动错误，复验用同版 ARM64 包，导入独立镜像名。启动只选上报、查询、授权所需服务和本机 UI。端口必须空闲。

```sh
export LAB="$(mktemp -d)"
export COMPOSE_PROJECT_NAME="m31rp$(openssl rand -hex 6)" RP_COMPOSE_PORT=18081
(
  cd "$LAB"
  git -C "$RP_COMPOSE_SOURCE" archive 493fab4c3c5eea8bcf794c79a9a1113b1c6cb96a \
    docker-compose.yml deploy/compose | tar -x
  for name in MINIO_PASSWORD POSTGRES_PASSWORD RABBITMQ_PASSWORD RP_INITIAL_ADMIN_PASSWORD
  do printf '%s=Ls8a%s\n' "$name" "$(openssl rand -hex 18)"; done > .env
  archive="$RP_ARM_IMAGES/docker.io_library_rabbitmq-481ba2c9d626-linux-arm64.tar"
  printf '19880321530692350fe54c43edcf479f51c34c8705f5ecbf190c185a31c2ce0e  %s\n' "$archive" | shasum -a 256 -c -
  docker load --input "$archive"
  cat > docker-compose.override.yml <<'YAML'
services:
  rabbitmq:
    image: rp-offline.invalid/docker.io/library/rabbitmq:481ba2c9d62614b7801e225692a631674ba7b126b584617742dbd09ef7e75ecc
YAML
  docker compose up --pull never -d api uat ui
  docker compose up --pull never -d --no-deps gateway index
  docker compose ps
)
```

等 API 与 UAT healthy。只在这个新实例上通过 [RP 授权接口](https://developers.reportportal.io/api-docs/authorization/) 和本机 /api/v1/api-docs 完成一次初始化。用新生成的初始管理员口令调用 POST /api/v1/project 创建 entryType 为 INTERNAL 的项目，名称取 clearing_ 加随机后缀。用 [POST /api/users](https://developers.reportportal.io/api-docs/service-api/create-user-by-admin/) 建两个不同的普通用户，分别设置 login、fullName、测试邮箱、独立随机口令、accountRole=USER、projectRole=MEMBER、defaultProject 为新项目。两位用户各自登录，用 GET /api/users 检查角色和项目，按授权文档各自申请 API key。初始管理员到此退出。读者是普通项目成员，应用只发 GET，未证明平台禁止该账号写入。

在 LAB 下分别以 0600 权限保存纯文本 writer.key 和 reader.key。binding.json 只含服务端一个 Project 对象。按实际生成的值填写 rp_project、reader_id、instance、binding_id，其余字段为 project=clearing、origin=http://127.0.0.1:18081、environment=m31、credential_ref=M31_RP_READER。保留该目录路径以及 COMPOSE_PROJECT_NAME 供验收和后续停机。切勿把整个 .env 传给测试或调查进程。

## 采集与核对

按造数端说明在回环启动专用 MCS，导出 MCS_ROOT、MCS_HOME，设置 MCS_DRIVER 为同版 producer/drive.py 的绝对路径，DEV_INPUTS 为公开输入目录。第一次先用 smoke 验证 SDK，它单独计数。执行每次命令会生成新的私有子目录。原次记录不能覆盖。失败时先保存该目录下的 cucumber.log、delivery.json 和 messages.ndjson。

```sh
for family in smoke J02 J03 J19 J12
do
  capture=$(bundle exec ruby collect.rb "$LAB" "$family")
  printf '%s\n' "$capture"
  ruby audit.rb --live "$capture" "$DEV_INPUTS"
  ruby audit.rb "$capture" "$DEV_INPUTS"
  if [ "$family" = J02 ]; then ruby controls.rb "$capture"; fi
done
```

collect.rb 的成功表示收到预定的 Cucumber 退出状态。必须再核对 audit.rb 结果。J02 的 --retry 1 重新执行四步并启用正确预期，故进程退出 0，原次仍有 CheckpointMismatch。其他三次应退出 1。readback.rb 查唯一运行标记、原次与重试、所有子步骤及每个所有者的日志页。首次 --live 保存 readback.json，之后 --live 强制全量复读相同内容。不指定 --live 时完全离线，无需读取密钥或 MCS 服务。原始 API 响应和本地造数凭据分别保存，身份响应只保留当前项目必要字段。调查回放仅使用授权的 readback.json，禁止使用同目录里的 MCS 回执。对外汇总只用 audit.rb 标准输出。

## 走读

J02 的原次是否足以说明金额差异？clearing_steps.rb 的 read_step 每次仅推进一个检查点。record_checkpoint 按测试助手提供的同单位字符串断言，保留原次 UUID 和 MCS 业务修订。audit.rb 的 attempt 以独立父级和子步骤 ID 划分两次执行。原次 Given 的 20 条诊断后还有第二页，业务前置条件在第 21 条。compare_business 按步骤对照实际正文和上报前的记录。包含 binaryContent 的记录单独检查归属，附件预览不作业务证据。controls.rb 在内存里撤掉第二页、替换正文、篡改重试关系、日志所有者和附件标记，都应拒绝。测试侧成功重试不能回答原次引擎使用了哪版报价。

验收时先停止专用 MCS，保留 RP。需要停机时在原 LAB 和原 COMPOSE_PROJECT_NAME 下执行 docker compose stop，保留数据卷和验收材料。这里没有发布、模型调用或生产侧写入。
