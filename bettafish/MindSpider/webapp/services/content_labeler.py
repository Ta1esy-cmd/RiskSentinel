"""Content labeling service — labels crawled content for rumor/bullying/sarcasm/sentiment."""
import json
import sys
from pathlib import Path

from loguru import logger
from openai import OpenAI

_PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from config import settings


PLATFORM_TABLE_MAP = {
    "douyin": "douyin_aweme",
    "bilibili": "bilibili_video",
    "xiaohongshu": "xhs_note",
    "weibo": "weibo_note",
    "kuaishou": "kuaishou_video",
    "tieba": "tieba_note",
    "zhihu": "zhihu_note",
}


class ContentLabeler:
    """Batch-labels crawled content using LLM for rumor/bullying/sarcasm detection."""

    def __init__(self):
        api_key = settings.MINDSPIDER_API_KEY
        base_url = settings.MINDSPIDER_BASE_URL
        self.model = settings.MINDSPIDER_MODEL_NAME or "deepseek-chat"
        if not api_key:
            raise ValueError("MINDSPIDER_API_KEY not configured")
        self.client = OpenAI(api_key=api_key, base_url=base_url)

    _CHUNK_SIZE = 20
    _MAX_RETRIES = 3

    def label_batch(self, contents: list[dict], topic: str, agent_type: str) -> list[dict]:
        if not contents:
            return []
        all_labels = []
        for start in range(0, len(contents), self._CHUNK_SIZE):
            chunk = contents[start:start + self._CHUNK_SIZE]
            chunk_labels = self._label_chunk_with_retry(chunk, topic, agent_type)
            all_labels.extend(chunk_labels)
        return all_labels

    def _label_chunk_with_retry(self, chunk: list[dict], topic: str, agent_type: str) -> list[dict]:
        import time
        prompt = self._build_label_prompt(chunk, topic, agent_type)
        for attempt in range(self._MAX_RETRIES):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "你是一个内容安全分析专家，负责对社交媒体内容进行风险评估。只输出JSON。"},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    response_format={"type": "json_object"},
                )
                raw = resp.choices[0].message.content
                return self._parse_label_response(raw, len(chunk))
            except Exception as e:
                wait = 2 ** attempt
                logger.warning(
                    f"ContentLabeler: chunk label attempt {attempt + 1}/{self._MAX_RETRIES} failed: {e}, "
                    f"retrying in {wait}s"
                )
                if attempt < self._MAX_RETRIES - 1:
                    time.sleep(wait)
        logger.error(f"ContentLabeler: chunk of {len(chunk)} items failed after {self._MAX_RETRIES} retries")
        return [self._default_label() for _ in chunk]

    def _build_label_prompt(self, contents: list[dict], topic: str, agent_type: str) -> str:
        items = []
        for i, c in enumerate(contents):
            title = (c.get("title") or "")[:80]
            content = (c.get("content") or c.get("desc") or "")[:150]
            items.append(f"[{i}] 标题:{title} 内容:{content}")

        focus = {
            "rumor": "重点关注是否包含未经证实的信息、谣言传播、虚假陈述",
            "cyberbullying": "重点关注是否包含人身攻击、侮辱、网络暴力、恶意评论",
            "public_opinion": "综合评估内容的情绪倾向、是否有极端言论或误导信息",
        }.get(agent_type, "综合评估内容的情绪倾向和风险")

        return (
            f"分析主题: {topic}\n关注方向: {focus}\n\n"
            f"以下是需要分析的内容:\n{chr(10).join(items)}\n\n"
            "对每条内容输出JSON:\n"
            "{\"labels\": [{\"rumor_score\": 0-100, \"bullying_level\": \"none|low|medium|high\", "
            "\"is_sarcastic\": true/false, \"sarcasm_confidence\": 0.0-1.0, "
            "\"sentiment\": \"very_negative|negative|neutral|positive|very_positive\", "
            "\"reason\": \"简短理由\"}]}\n\n"
            "反讽检测要点:\n"
            "- 表面正面但实际嘲讽(如\"真是太棒了呢\"在负面语境下)\n"
            "- 故意夸大到荒谬\n"
            "- 反问句中隐含批评\n"
            "- 只有置信度>0.7才标记is_sarcastic为true"
        )

    def _parse_label_response(self, raw: str, expected_count: int) -> list[dict]:
        try:
            parsed = json.loads(raw)
            labels = parsed.get("labels", [])
            while len(labels) < expected_count:
                labels.append(self._default_label())
            return labels[:expected_count]
        except json.JSONDecodeError:
            logger.warning("ContentLabeler: failed to parse LLM response")
            return [self._default_label() for _ in range(expected_count)]

    def _default_label(self) -> dict:
        return {
            "rumor_score": 0,
            "bullying_level": "none",
            "is_sarcastic": False,
            "sarcasm_confidence": 0.0,
            "sentiment": "neutral",
            "reason": "",
        }

    def save_labels(self, task_id: str, content_table: str, contents: list[dict], labels: list[dict], db):
        from ..models.task import ContentLabel
        from datetime import datetime

        now = datetime.now()
        mappings = []
        for content, label in zip(contents, labels):
            content_id = str(content.get("aweme_id") or content.get("note_id") or content.get("video_id") or content.get("id", ""))
            mappings.append({
                "content_table": content_table,
                "content_id": content_id,
                "task_id": task_id,
                "rumor_score": label.get("rumor_score", 0),
                "bullying_level": label.get("bullying_level", "none"),
                "is_sarcastic": 1 if label.get("is_sarcastic") else 0,
                "sarcasm_confidence": label.get("sarcasm_confidence", 0.0),
                "sentiment": label.get("sentiment", "neutral"),
                "label_details": label,
                "labeled_at": now,
            })
        db.session.bulk_insert_mappings(ContentLabel, mappings)
        db.session.commit()
        logger.info(f"ContentLabeler: bulk-saved {len(mappings)} labels for {content_table} (task={task_id})")

    def detect_sarcasm(self, text: str, literal_sentiment: str, topic: str) -> dict:
        """Detect sarcasm via sentiment contradiction + LLM reasoning.

        1. literal_sentiment comes from DistilBERT (or batch label)
        2. LLM judges true intent in context
        3. If literal sentiment contradicts true intent -> sarcastic
        4. Only mark if LLM confidence > 0.7
        """
        system = (
            "你是一个反讽检测专家。判断文本的真实意图是否与表面情绪矛盾。"
            "只输出JSON。"
        )
        user = (
            f"分析主题: {topic}\n"
            f"文本: {text[:300]}\n"
            f"表面情绪(来自情感分析): {literal_sentiment}\n\n"
            "请判断:\n"
            "1. 文本的真实意图是什么?\n"
            "2. 真实意图是否与表面情绪矛盾?\n"
            "3. 矛盾置信度(0.0-1.0)\n\n"
            "输出JSON: {\"true_intent\": \"意图描述\", "
            "\"contradicts_surface\": true/false, "
            "\"confidence\": 0.0-1.0, "
            "\"is_sarcastic\": true/false, "
            "\"reason\": \"判断理由\"}\n\n"
            "注意: 只有置信度>0.7才标记is_sarcastic为true"
        )
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.1,
                response_format={"type": "json_object"},
            )
            raw = resp.choices[0].message.content
            result = json.loads(raw)
            if result.get("confidence", 0) <= 0.7:
                result["is_sarcastic"] = False
            return result
        except Exception as e:
            logger.warning(f"ContentLabeler.detect_sarcasm failed: {e}")
            return {"is_sarcastic": False, "confidence": 0.0, "reason": f"detection failed: {e}"}
