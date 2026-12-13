# NODES.md

全部自定义节点清单，按类别列出。

## csimpletools/image

| 节点 | 功能 |
|------|------|
| `CSimpleImageListSize` | 返回 image list 的图片数量。 |
| `CSimpleImageListPack` | 每 `pack` 张一组切分 image list，输出分组后的 list 和组数。 |
| `CSimpleImageListUnpack` | 取出第 `unpack` 项（从 0 开始）并展开为新的 image list，越界时输出空 list。 |
| `CSimpleImageListLoad` | 把目录内图片（`.jpg` / `.jpeg` / `.png` / `.webp`）加载为 image list，可选含子目录及 `start` / `batch` 切片。每次运行都重新扫描目录。 |
| `CSimpleImageListLoadOnce` | 同 `CSimpleImageListLoad`，但输入不变时复用缓存，不重新扫描目录。 |
| `CSimpleImageListSave` | 把 image list 逐张保存为 `{prefix}_{序号:04d}[_{suffix}].png`；`use_index` 关闭后文件名为 `{prefix}[_{suffix}].png`。文件已存在时：`overwrite` 打开则覆盖，关闭则顺延序号（`use_index` 关闭时在整个文件名最后加 4 位序号）。`clean_before_save` 开启时先清空目录内文件；`filename_prefix` / `filename_suffix` 支持列表输入，第 i 项用第 i 个。 |
| `CSimpleImageSave` | 保存单张图或 batch（逐帧），命名规则同 `CSimpleImageListSave`，不覆盖已有文件；原图原样透传。 |

## csimpletools/workflow

| 节点 | 功能 |
|------|------|
| `CSimpleDirectoryImageCount` | 统计目录内（不含子目录）的图片数量，并回传 `directory`。 |
| `CSimpleDirectoryImageGroup` | 统计图片数量，并按 `group_size` 计算组数 `ceil(count / group_size)`。 |
| `CSimpleDirectoryClean` | 删除目录内所有文件（不含子目录），并回传 `directory`。 |
| `CSimpleFirstExistingDirectory` | 在最多 5 个候选目录中返回第一个存在且非空的目录，都不满足则返回空字符串。 |
| `CSimpleLoopStep` | 按 `step` 和 `step_size` 计算闭区间索引 `from_index` / `to_index`，不读文件系统。 |
| `CSimpleAnyPassthrough` | 原样透传 `value`；5 个 `after_*` 引脚只用于约束执行顺序。 |
| `CSimpleAnyReroute` | 单输入单输出的任意类型 reroute。 |
| `CSimpleAnyRerouteNamed` | 同 `CSimpleAnyReroute`，但槽位名固定为 `value`，不随接入类型变化。 |
| `CSimpleFormattedString` | 按模板把接入的值（`{a}`..`{z}`，由 `input_count` 启用前 N 个）和当前时间（`{date:strftime 格式}`）格式化为字符串；模板出错时原样返回模板。 |
| `CSimpleTimestamp` | 输出当前 Unix 时间戳：`time` 为当前时间减去 `from_time`，`avg_time` 为 `time / (times + 1)`。 |
| `CSimpleShowTextList` | 把一个或多个文本输入合并为多行字符串显示，并输出 `text`。 |
