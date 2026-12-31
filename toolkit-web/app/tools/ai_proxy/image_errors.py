"""User-facing image provider errors. Preserve unknown messages and billing semantics."""
import re


def explain(message: str, *, code: str = '') -> str:
    raw = str(message or '')
    text = f'{code} {raw}'.lower()
    if ('size of tensor' in text and 'must match' in text) or 'sizes of tensors must match' in text:
        return ('模型处理图片时发生尺寸不匹配。使用局部重绘时，请确认原图与黑白蒙版的宽高完全一致，'
                '不要用截图代替蒙版；若两图已一致仍报错，请联系管理员并提供任务编号。')
    if re.search(r'(image|mask).*(resolution|dimensions?).*(invalid|range|match|same|exceed)', text) or re.search(r'(invalid|unsupported).*(image|mask).*(resolution|dimensions?)', text):
        return '图片尺寸不符合要求：原图和蒙版宽高均须为 512–4096 像素，局部重绘的两张图尺寸必须完全一致。'
    if any(term in text for term in ('invalidimage', 'invalid image', 'cannot identify image', 'decode image', 'image decode', 'unsupported image format')):
        return '模型无法读取图片，文件可能损坏或编码不受支持。请另存为 PNG/JPG 后重新上传。'
    if any(term in text for term in ('download image', 'download the image', 'image download', 'download failed', 'downloadfailed', 'invalidurl', 'failed to fetch')):
        return '模型无法下载图片，上传链接可能已过期或暂时不可访问。请重新上传原图和蒙版后再试。'
    if any(term in text for term in ('data_inspection_failed', 'datainspectionfailed', 'inappropriate content')):
        return '图片或提示词未通过模型服务的内容检查，请调整素材或描述后再试。'
    if any(term in text for term in ('throttling', 'rate limit', 'too many requests')):
        return '图片处理服务当前请求较多，请稍后重试。'
    if any(term in text for term in ('timed out', 'timeout')):
        return '图片处理服务响应超时，请先核实原任务状态，避免重复提交。'
    return raw or str(code or '')


def output_message(output: dict) -> str:
    message, code = output.get('message'), output.get('code')
    if not message and not code:
        for result in output.get('results') or []:
            if isinstance(result, dict) and (result.get('message') or result.get('code')):
                message, code = result.get('message'), result.get('code')
                break
    return explain(message, code=str(code or ''))
