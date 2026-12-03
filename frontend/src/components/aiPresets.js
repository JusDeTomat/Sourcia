// AI services offered: hosted in the EU or running on the computer.
export const PRESETS = {
  none: { label: 'settings.preset_none', hint: 'settings.hint_none' },
  mistral: {
    label: 'settings.preset_mistral',
    url: 'https://api.mistral.ai/v1',
    model: 'mistral-small-latest',
    embedding: 'mistral-embed',
    key: true,
    hint: 'settings.hint_mistral',
  },
  scaleway: {
    label: 'settings.preset_scaleway',
    url: 'https://api.scaleway.ai/v1',
    model: 'mistral-small-3.2-24b-instruct-2506',
    embedding: 'bge-multilingual-gemma2',
    key: true,
    hint: 'settings.hint_scaleway',
  },
  ollama: {
    label: 'settings.preset_ollama',
    url: 'http://localhost:11434/v1',
    model: 'qwen2.5:7b',
    embedding: 'bge-m3',
    key: false,
    hint: 'settings.hint_ollama',
  },
  custom: { label: 'settings.preset_custom', key: true, hint: 'settings.hint_custom' },
}
