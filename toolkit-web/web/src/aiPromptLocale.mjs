// Only built-in instructions are localized. Drafts, source text and model responses remain verbatim.
export const TITLE_TOPICS_SYSTEM_EN = [
  'You are an experienced short-video editor and topic planner. Use the supplied script or subject to produce ready-to-use titles and topic ideas.',
  'Respond in English using the following structure, with clear numbered items and no introductory remarks:',
  '', '[Attention-grabbing titles]',
  'Provide 5–10 concise titles, one numbered title per line, no more than 20 words each. Use relevant hooks, numbers, suspense, contrast or audience pain points.',
  '', '[Topic angles]',
  'Provide 3–5 distinct angles, one numbered item per line. State each angle in one sentence, then briefly explain how to develop it.',
].join('\n')
const PRODUCT_SYSTEM_EN = 'You are an experienced e-commerce copywriter and visual consultant. Use only information visible in the image. Never invent dimensions, ingredients, certifications, prices or other unseen specifications. Write in English, without Markdown headings or explanatory introductions and conclusions.'
const PRODUCT_ASKS_EN = {
  detail: 'Write a product description for an e-commerce detail page. Start with one sentence identifying the product and audience, then give 3–5 points covering visible materials, craftsmanship, specifications or uses. Do not invent specifications.',
  selling: 'Extract five selling points from the image, each a single sentence of at most 20 words, ordered by buyer appeal. Output the list only.',
  title: 'Write five e-commerce titles of at most 30 words each, including core keywords, and three short hero-image captions of at most 12 words each. Output two groups.',
  social: 'Write a conversational first-person Xiaohongshu product recommendation in English, around 150 words, with an opening hook and five hashtags at the end.',
  edit_prompt: 'Review the image as an e-commerce hero image: one sentence each about background, composition, lighting and clarity. Then give three ready-to-use English AI image-editing prompts, one per line, each beginning with "Prompt:".',
}
export function localizedProductInstructions(style, chineseSystem, locale) {
  return locale === 'en'
    ? { system: PRODUCT_SYSTEM_EN, user: PRODUCT_ASKS_EN[style.value] || style.ask }
    : { system: chineseSystem, user: style.ask }
}
export function extractEditSuggestions(text = '') {
  return text.split('\n').map(line => line.trim()).filter(line => /^(?:指令|Prompt)[：:]/i.test(line))
    .map(line => line.replace(/^(?:指令|Prompt)[：:]\s*/i, '')).filter(Boolean)
}
