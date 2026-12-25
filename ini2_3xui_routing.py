#!/usr/bin/env python3
"""把 subconverter 外部配置 INI 转成 3x-ui 全局路由规则 YAML。
只输出 proxy-groups / rule-providers / rules 三段：
节点由 3x-ui 面板生成，代理组用 include-all + filter 自动纳入，不展开节点名。
用法: python3 ini2_3xui_routing.py 输入.ini 输出.yaml
依赖: pip install pyyaml"""
import re, sys
import yaml

ini_path, out_path = sys.argv[1], sys.argv[2]

rulesets, groups = [], []
for raw in open(ini_path, encoding="utf-8"):
    line = raw.strip()
    if not line or line.startswith((";", "#", "[")):
        continue
    if line.startswith("ruleset="):
        name, _, rest = line[8:].partition(",")
        rulesets.append((name.strip(), rest.strip()))
    elif line.startswith("custom_proxy_group="):
        groups.append(line[len("custom_proxy_group="):].split("`"))

proxy_groups = []
for parts in groups:
    name, gtype, members = parts[0], parts[1], parts[2:]
    group = {"name": name, "type": gtype}
    refs = [m[2:] for m in members if m.startswith("[]")]
    filters = [m for m in members
               if m and not m.startswith(("[]", "http"))
               and not re.fullmatch(r"[\d,]+", m)]
    if gtype in ("url-test", "fallback", "load-balance"):
        group["include-all"] = True
        if filters and filters != [".*"]:
            group["filter"] = filters[0]
        if len(parts) >= 4 and parts[-2].startswith("http"):
            group["url"] = parts[-2]
            # 测速参数格式: 间隔[,超时][,容差]，如 300,,50 = 间隔300秒/容差50ms
            params = parts[-1].split(",")
            if params[0]:
                group["interval"] = int(params[0])
            if len(params) > 1 and params[1]:
                group["timeout"] = int(params[1])
            if len(params) > 2 and params[2]:
                group["tolerance"] = int(params[2])
    if refs:
        group["proxies"] = refs
    proxy_groups.append(group)

rule_providers, rules, seen = {}, [], {}
for name, rest in rulesets:
    if rest.startswith("[]"):
        rule = rest[2:]
        rules.append(f"MATCH,{name}" if rule == "FINAL" else f"{rule},{name}")
        continue
    key = re.sub(r"\W+", "_", rest.rsplit("/", 1)[-1].removesuffix(".list"))
    if key in seen and seen[key] != rest:
        key += "_2"
    if key not in seen:
        seen[key] = rest
        rule_providers[key] = {
            "type": "http",
            "behavior": "classical",
            # ACL4SSR 的 .list 是纯文本逐行规则，必须声明 format: text，
            # 否则 mihomo 按 YAML payload 解析会得到空规则集
            "format": "text",
            "url": rest,
            "path": f"./ruleset/{key}.list",
            "interval": 86400,
        }
    rules.append(f"RULE-SET,{key},{name}")

doc = {"proxy-groups": proxy_groups, "rule-providers": rule_providers, "rules": rules}
with open(out_path, "w", encoding="utf-8") as f:
    f.write("# 3x-ui 全局路由规则：仅代理组 + 规则提供者 + 规则，节点由面板生成，include-all 自动纳入\n")
    yaml.safe_dump(doc, f, allow_unicode=True, sort_keys=False)
print(f"wrote {out_path}: {len(proxy_groups)} groups, "
      f"{len(rule_providers)} rule-providers, {len(rules)} rules")
