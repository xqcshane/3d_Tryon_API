# 衣服自动蒙皮 · 前端接入示例

服务地址为 `http://localhost:5577`，可在 [Swagger UI](http://localhost:5577/docs) 试传。[字段清单 JSON](rig-fields.json) 用于前端对接，实际请求用 FormData 上传文件，成功后用 Blob 接收衣服。

## POST /rig

两个字段均必填，每个文件最多 128 MiB。人体和衣服需处于同一姿势和坐标系。

| FormData 键 | JS 类型 | 示例文件 | 内容 |
|---|---|---|---|
| `avatar` | File | S30_F017_avatar.glb | 已绑定骨骼的人体 |
| `garment` | File | S30_F017_draped.glb | 无骨骼、无动画的衣服 |

HTTP 200 返回 `model/gltf-binary`，响应头为 `Content-Disposition: attachment; filename="rigged.glb"`。文件只含衣服及其绑定骨骼。响应体直接是 GLB 字节，没有 URL 或 Base64 字段。

### 浏览器上传与下载

示例假设前端通过同源代理访问 /rig。前端与服务端口不同时，请配置开发服务器代理或反向代理。浏览器会自动设置 multipart 边界，请勿手动设置 Content-Type。

```js
async function downloadRigged({ avatar, garment }) {
  const form = new FormData();
  for (const [key, file] of Object.entries({ avatar, garment })) {
    if (!(file instanceof File)) throw new Error("请选择文件 " + key);
    if (file.size > 128 * 1024 * 1024) throw new Error(key + " 超过 128 MiB");
    form.append(key, file);
  }
  const res = await fetch("/rig", { method: "POST", body: form });
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({}));
    const message = Array.isArray(detail)
      ? detail.map(e => e.loc.join(".") + " " + e.msg).join(", ")
      : detail;
    throw new Error(message || "HTTP " + res.status);
  }
  const blob = await res.blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "rigged.glb";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  return blob;
}

// 页面中两个 input[type=file] 的 id 分别为 avatar、garment。
downloadRigged({
  avatar: document.querySelector("#avatar").files[0],
  garment: document.querySelector("#garment").files[0]
}).catch(err => alert(err.message));
```

### 错误 JSON

HTTP 413 表示任一文件超限。

```json
{"detail":"Maximum 128 MiB per GLB"}
```

HTTP 422 表示模型无法处理或字段校验失败。前端需要兼容字符串和数组两种 detail。

```json
{"detail":"Invalid or unsupported GLB. Check body skin and static garment."}
```

缺少 garment 时，loc 的最后一项为缺失的字段名。

```json
{"detail":[{"type":"missing","loc":["body","garment"],"msg":"Field required","input":null}]}
```

## GET /health

无需传参。服务可用时返回 HTTP 200 和以下 JSON。

```json
{"status":"ok"}
```
