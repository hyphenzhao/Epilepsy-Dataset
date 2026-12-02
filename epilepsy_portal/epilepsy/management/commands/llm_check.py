"""`python manage.py llm_check` —— 内网 LLM 连通性诊断命令。

用法::

    python manage.py llm_check
    python manage.py llm_check "请把下面这句话翻译成英文：患者今日无发作"
"""

from django.core.management.base import BaseCommand

from epilepsy.llm import health_check


class Command(BaseCommand):
    help = "检查内网 LLM 接口连通性并做一次最小对话"

    def add_arguments(self, parser):
        parser.add_argument(
            "prompt",
            nargs="?",
            default="你好，请只回复两个字：收到",
            help="测试用提示词",
        )
        parser.add_argument("--timeout", type=float, default=None, help="读超时秒数")

    def handle(self, *args, **options):
        result = health_check(prompt=options["prompt"], timeout=options["timeout"])

        self.stdout.write("LLM 配置:")
        self.stdout.write(f"  enabled = {result['enabled']}")
        self.stdout.write(f"  url     = {result['url']}")
        self.stdout.write(f"  model   = {result['model']}")
        self.stdout.write(f"  耗时    = {result['latency_ms']} ms")

        if result["ok"]:
            self.stdout.write(self.style.SUCCESS(f"连通正常，模型回复：{result['reply']!r}"))
            return
        self.stderr.write(self.style.ERROR(f"调用失败：{result['error']}"))
