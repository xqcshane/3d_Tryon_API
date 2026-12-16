# EasyWear GLB 自动蒙皮 API

[前端接口与输入输出示例](docs/api-demo.md) · [接口字段 JSON](docs/rig-fields.json)

HTTP 接口在 `main.py`，自动蒙皮实现在 `algorithms/rig.py`。后续算法可在 `algorithms/` 下新增模块。

需要 Bash、Docker 和支持 `--wait` 与 `--wait-timeout` 的 Compose v2。在仓库目录执行

```sh
bash deploy.sh
```

脚本自动构建、后台启动并等待容器健康检查，启动等待上限为 120 秒。更新代码后可再次执行。部署到远程服务器时，把 localhost 换成服务器地址。

打开 http://localhost:5577/docs 可直接上传。也可用下列命令（Windows PowerShell 用 curl.exe）。

```sh
curl -fS http://localhost:5577/rig -F "avatar=@S30_F017_avatar.glb" -F "garment=@S30_F017_draped.glb" -o S30_F017_rigged.glb
```

POST /rig 接受 multipart/form-data，成功返回 model/gltf-binary，仅含衣服、原衣服材质纹理及骨骼。单文件上限 128 MiB，超限返回 413，输入格式错误返回 422。服务默认无鉴权，仅建议在可信网络运行。对外开放前请在网关配置鉴权和请求大小限制。

## 输入和算法

- 使用资源内嵌的 GLB 2.0。人体默认姿势和衣服必须空间对齐，单位一致。衣服应为静态、无蒙皮、无共享网格实例的模型。请先解压 Draco 或 Meshopt，展开稀疏属性。
- 优先选择名为 body 的蒙皮节点或网格，否则按顶点数选择最大蒙皮网格。用骨骼世界矩阵和逆绑定矩阵计算人体当前静止姿势。
- 复制所选蒙皮的关节和祖先层级，按衣服节点变换重建逆绑定矩阵。每个衣服顶点按距离平方的倒数混合附近 8 个人体顶点的权重，保留最强的 4 个影响并归一化。保留衣服原网格、UV 和材质，不复制人体网格或动画。
- 不做自动对齐、布料仿真或碰撞修复。宽松裙摆、腋下等靠近多个部位的区域请用目标动作检查，必要时局部修权重。

## 本地验证

Python 3.12 环境下运行以下命令。请使用独立的输出路径，模型不随仓库发布。

```sh
pip install -r requirements.txt httpx
python verify.py avatar.glb garment.glb output.glb
```

验证脚本通过 FastAPI 测试客户端检查健康接口、错误输入、实际上传、关节索引、权重归一化、静止姿势矩阵和材质。停止容器使用 docker compose down。
