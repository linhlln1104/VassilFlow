# 文件路径使用示例

## 三种路径类型

VassilFlow 的文件上传系统返回三种不同的路径，每种路径用于不同的场景：

### 1. 实际文件系统路径 (path)

```
{VASSILFLOW_HOME}/users/{user_id}/threads/{thread_id}/user-data/uploads/document.pdf
```

API 返回的是**绝对路径**，且上传文件按用户分桶。`{VASSILFLOW_HOME}` 表示实际的运行时数据根目录：优先使用 `VASSILFLOW_HOME`；未设置时使用 `VASSILFLOW_PROJECT_ROOT/.vassilflow/`；两个环境变量都未设置时，才使用当前启动目录下的 `.vassilflow/`。

**用途：**
- 文件在服务器文件系统中的实际位置
- 用于直接文件系统访问、备份、调试等

**示例：**
```python
# Python 代码中直接访问：解析当前用户上传桶，不要手写路径
from vassilflow.uploads.manager import get_uploads_dir

file_path = get_uploads_dir("abc123") / "document.pdf"
content = file_path.read_bytes()
```

An absolute `memory.storage_path` overrides the default user memory file and therefore opts out of its normal per-user path separation. Personal-agent memory still uses the user/agent directory.

## Host, sandbox, and HTTP paths

For owner `user-123`, thread `thread-456`, and uploaded file `report.pdf`:

| Consumer           | Example                                                                         |
| ------------------ | ------------------------------------------------------------------------------- |
| Gateway filesystem | `{runtime_home}/users/user-123/threads/thread-456/user-data/uploads/report.pdf` |
| Agent tool         | `/mnt/user-data/uploads/report.pdf`                                             |
| Browser            | `/api/threads/thread-456/artifacts/mnt/user-data/uploads/report.pdf`            |

The sandbox sees `/mnt/user-data/workspace`, `/mnt/user-data/uploads`, and `/mnt/user-data/outputs`. An ACP workspace uses its separate mapping; do not assume it is the same directory as `user-data/workspace`.

Use host paths only in trusted backend code. Give virtual paths to agent tools and artifact URLs to browsers. Artifact requests still require authentication and thread ownership; the URL is not a public sharing token. URL-encode dynamic path segments and use URLs returned by the upload API when available.

## Backend example

// 下载文件
const downloadUrl = `/api/threads/${threadId}/artifacts/mnt/user-data/uploads/${filename}?download=true`;
window.open(downloadUrl);

// 在新窗口预览
const viewUrl = `/api/threads/${threadId}/artifacts/mnt/user-data/uploads/${filename}`;
window.open(viewUrl, '_blank');

// 使用 fetch API 获取
const response = await fetch(viewUrl);
const blob = await response.blob();
```

## 完整使用流程示例

### 场景：前端上传文件并让 Agent 处理

```typescript
// 1. 前端上传文件
async function uploadAndProcess(threadId: string, file: File) {
  // 上传文件
  const formData = new FormData();
  formData.append('files', file);

  const uploadResponse = await fetch(
    `/api/threads/${threadId}/uploads`,
    {
      method: 'POST',
      body: formData
    }
  );

  const uploadData = await uploadResponse.json();
  const fileInfo = uploadData.files[0];

  console.log('文件信息：', fileInfo);
  // {
  //   filename: "report.pdf",
  //   // path / markdown_path 是绝对路径；下面按默认数据目录 backend/.vassilflow 示例
  //   path: "/srv/vassilflow/backend/.vassilflow/users/default/threads/abc123/user-data/uploads/report.pdf",
  //   virtual_path: "/mnt/user-data/uploads/report.pdf",
  //   artifact_url: "/api/threads/abc123/artifacts/mnt/user-data/uploads/report.pdf",
  //   markdown_file: "report.md",
  //   markdown_path: "/srv/vassilflow/backend/.vassilflow/users/default/threads/abc123/user-data/uploads/report.md",
  //   markdown_virtual_path: "/mnt/user-data/uploads/report.md",
  //   markdown_artifact_url: "/api/threads/abc123/artifacts/mnt/user-data/uploads/report.md"
  // }

  // 2. 发送消息给 Agent
  await sendMessage(threadId, "请分析刚上传的 PDF 文件");

  // Agent 会自动看到文件列表，包含：
  // - report.pdf (虚拟路径: /mnt/user-data/uploads/report.pdf)
  // - report.md (虚拟路径: /mnt/user-data/uploads/report.md)

  // 3. 前端可以直接访问转换后的 Markdown
  const mdResponse = await fetch(fileInfo.markdown_artifact_url);
  const markdownContent = await mdResponse.text();
  console.log('Markdown 内容：', markdownContent);

  // 4. 或者下载原始 PDF
  const downloadLink = document.createElement('a');
  downloadLink.href = fileInfo.artifact_url + '?download=true';
  downloadLink.download = fileInfo.filename;
  downloadLink.click();
}
```

## 路径转换表

| 场景 | 使用的路径类型 | 示例 |
|------|---------------|------|
| 服务器后端代码直接访问 | `path` | `{VASSILFLOW_HOME}/users/default/threads/abc123/user-data/uploads/file.pdf` |
| Agent 工具调用 | `virtual_path` | `/mnt/user-data/uploads/file.pdf` |
| 前端下载/预览 | `artifact_url` | `/api/threads/abc123/artifacts/mnt/user-data/uploads/file.pdf` |
| 备份脚本 | `path` | `{VASSILFLOW_HOME}/users/default/threads/abc123/user-data/uploads/file.pdf` |
| 日志记录 | `path` | `{VASSILFLOW_HOME}/users/default/threads/abc123/user-data/uploads/file.pdf` |

`path` 是绝对路径。上表中的 `{VASSILFLOW_HOME}` 优先取 `VASSILFLOW_HOME`；未设置时取 `VASSILFLOW_PROJECT_ROOT/.vassilflow/`；两个环境变量都未设置时，才取当前启动目录下的 `.vassilflow/`。其中的 `users/default/` 是上传所属用户，换用户时该段会变，所以后端代码请用 `get_uploads_dir(thread_id)` 解析，不要按上表拼字符串。

## 代码示例集合

### Python - 后端处理

```python
from vassilflow.uploads.manager import get_uploads_dir

def process_uploaded_file(thread_id: str, filename: str):
    # 使用实际路径：Gateway 的上传落在解析后用户的桶里，
    # 即 .vassilflow/users/{user_id}/threads/{thread_id}/user-data/uploads/
    base_dir = get_uploads_dir(thread_id)
    file_path = base_dir / filename

    # 直接读取
    with open(file_path, 'rb') as f:
        content = f.read()

    return content
```

### JavaScript - 前端访问

```javascript
// 列出已上传的文件
async function listUploadedFiles(threadId) {
  const response = await fetch(`/api/threads/${threadId}/uploads/list`);
  const data = await response.json();

  // 为每个文件创建下载链接
  data.files.forEach(file => {
    console.log(`文件: ${file.filename}`);
    console.log(`下载: ${file.artifact_url}?download=true`);
    console.log(`预览: ${file.artifact_url}`);

    // 如果是文档，还有 Markdown 版本
    if (file.markdown_artifact_url) {
      console.log(`Markdown: ${file.markdown_artifact_url}`);
    }
  });

  return data.files;
}

// 删除文件
async function deleteFile(threadId, filename) {
  const response = await fetch(
    `/api/threads/${threadId}/uploads/${filename}`,
    { method: 'DELETE' }
  );
  return response.json();
}
```

### React 组件示例

```tsx
import React, { useState, useEffect } from 'react';

interface UploadedFile {
  filename: string;
  size: number;
  path: string;
  virtual_path: string;
  artifact_url: string;
  extension: string;
  modified: number;
  markdown_artifact_url?: string;
}

function FileUploadList({ threadId }: { threadId: string }) {
  const [files, setFiles] = useState<UploadedFile[]>([]);

  useEffect(() => {
    fetchFiles();
  }, [threadId]);

  async function fetchFiles() {
    const response = await fetch(`/api/threads/${threadId}/uploads/list`);
    const data = await response.json();
    setFiles(data.files);
  }

uploads_dir = get_paths().sandbox_uploads_dir(
    "thread-456", user_id="user-123"
)
report_path = uploads_dir / "report.pdf"
```

For arbitrary virtual paths, use `Paths.resolve_virtual_path()` and the Gateway's existing path/authorization helpers. Do not join user-supplied paths directly to a runtime directory.

## Docker-outside-of-Docker

When Gateway controls the host Docker daemon, the daemon resolves bind mounts on the host. Set `VASSILFLOW_HOST_BASE_DIR` to the host path corresponding to Gateway's `VASSILFLOW_HOME`. A path valid only inside Gateway is not a valid host bind-mount source. Native Windows paths must retain their drive and separators; use the supplied host-path helpers.

See [uploads](FILE_UPLOAD.md), [configuration](CONFIGURATION.md), and the actual mounts in [docker/docker-compose.yaml](../../docker/docker-compose.yaml).
