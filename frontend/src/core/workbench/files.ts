import type { ThreadFile } from "./api";

export interface FileNode {
  name: string;
  path: string;
  file: ThreadFile | null;
  children: FileNode[];
}

const PREFIX = "/mnt/user-data/";

/** Folders first, then files, both by name. */
export function buildFileTree(files: readonly ThreadFile[]): FileNode[] {
  const root: FileNode = { name: "", path: "", file: null, children: [] };
  const folders = new Map<string, FileNode>([["", root]]);
  const folder = (path: string): FileNode => {
    const known = folders.get(path);
    if (known) return known;
    const cut = path.lastIndexOf("/");
    const node: FileNode = {
      name: path.slice(cut + 1),
      path,
      file: null,
      children: [],
    };
    folders.set(path, node);
    folder(cut < 0 ? "" : path.slice(0, cut)).children.push(node);
    return node;
  };
  for (const file of files) {
    const path = file.path.replace(PREFIX, "");
    const cut = path.lastIndexOf("/");
    folder(cut < 0 ? "" : path.slice(0, cut)).children.push({
      name: path.slice(cut + 1),
      path: file.path,
      file,
      children: [],
    });
  }
  const sort = (node: FileNode) => {
    node.children.sort(
      (left, right) =>
        Number(left.file !== null) - Number(right.file !== null) ||
        left.name.localeCompare(right.name),
    );
    node.children.forEach(sort);
  };
  sort(root);
  return root.children;
}

export function filterFiles(files: readonly ThreadFile[], query: string) {
  const wanted = query.trim().toLowerCase();
  return wanted
    ? files.filter((file) =>
        file.path.replace(PREFIX, "").toLowerCase().includes(wanted),
      )
    : [...files];
}
