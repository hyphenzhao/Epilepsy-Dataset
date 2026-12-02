"""配置内网 vLLM（OpenAI 兼容）为报告生成后端，并创建测试患者。

用法（在 epilepsy_portal 目录下）：
    python _setup_llm_backend.py
"""

import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "epilepsy_portal.settings.base")
django.setup()

from datetime import date  # noqa: E402

from epilepsy.models import OllamaServer, Patient  # noqa: E402

SYSTEM_PROMPT = (
    "你是一名癫痫中心的神经内科医师。请基于给定患者的结构化数据，"
    "生成一份规范的中文病历摘要式报告，结构如下：\n"
    "1. 一般情况\n2. 现病史与发作特点\n3. 既往史与家族史\n"
    "4. 头皮视频脑电图（EEG）所见：背景活动、发作间期放电、发作期图形与起始部位\n"
    "5. SEEG 所见：电极覆盖、发作间期与发作期放电、起始模式与定位\n"
    "6. 影像学（MRI / PET）\n7. 综合定位诊断假说\n8. 下一步评估与治疗建议\n"
    "要求：仅依据提供的字段内容，不得编造；字段为空或缺失时明确写“信息未提供”；"
    "使用 Markdown 标题与列表输出，不要输出与报告无关的解释。"
)

server, created = OllamaServer.objects.get_or_create(
    provider="openai",
    api_base_url="http://10.30.50.38:11021/v1",
    model="Qwen3.6-35b-a3b1",
    defaults={"name": "内网 vLLM"},
)
server.name = "内网 vLLM"
server.provider = "openai"
server.api_base_url = "http://10.30.50.38:11021/v1"
server.prompt = SYSTEM_PROMPT
server.enable_thinking = True
server.is_enabled = True
server.save()
# 只保留这一个启用
OllamaServer.objects.exclude(pk=server.pk).update(is_enabled=False)

print(f"LLM 后端 {'已创建' if created else '已更新'}: {server.display_name}")
print(f"  服务类型  : {server.get_provider_display()}")
print(f"  API 地址  : {server.base_url}")
print(f"  已启用    : {server.is_enabled}")
print(f"  prompt len: {len(server.prompt)}")

patient, p_created = Patient.objects.get_or_create(
    name="张测试",
    defaults={
        "gender": "M",
        "handedness": "R",
        "department": "功能神经外科",
        "bed_number": "TEST-01",
        "birthday": date(1990, 5, 20),
        "admission_date": date(2026, 1, 10),
    },
)
print(f"\n测试患者 {'已创建' if p_created else '已存在'}: id={patient.pk} {patient.name}")
