---
name: find-shot
description: 查询本地人工核实过的镜头标签与时间。缺少证据时返回缺素材。
---
在教学项目根目录执行 python edit.py find reminder。动作可用 question、reminder、reply、rule。把 file、原片秒数和依据一起返回。缺失时停下，不拿字幕或相似画面替代。索引只覆盖人工确认过的候选，不能据此断言产品没有某功能。
