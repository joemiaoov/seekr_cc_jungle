// Local settings persistence (replaces the old jungle_config.json).
// Everything is best-effort: when localStorage is unavailable (e.g. some
// file:// contexts) we silently fall back to in-memory defaults.

const PREFIX = 'jungle.';

const DEFAULTS = {
  difficulty: 'medium',
  humanFirst: true,
  aiVsAi: false,
  soundEnabled: true,
  boardFlipped: false,
};

function readRaw(key) {
  try {
    return window.localStorage.getItem(PREFIX + key);
  } catch (_) {
    return null;
  }
}

function writeRaw(key, value) {
  try {
    window.localStorage.setItem(PREFIX + key, String(value));
  } catch (_) {
    /* storage unavailable — keep the in-memory copy only */
  }
}

export function loadSettings() {
  const parseBool = (raw, fallback) => {
    if (raw === null || raw === undefined) return fallback;
    return raw === 'true' || raw === '1';
  };
  const difficulty = readRaw('difficulty');
  return {
    difficulty: ['easy', 'medium', 'hard'].includes(difficulty) ? difficulty : DEFAULTS.difficulty,
    humanFirst: parseBool(readRaw('humanFirst'), DEFAULTS.humanFirst),
    aiVsAi: parseBool(readRaw('aiVsAi'), DEFAULTS.aiVsAi),
    soundEnabled: parseBool(readRaw('soundEnabled'), DEFAULTS.soundEnabled),
    boardFlipped: parseBool(readRaw('boardFlipped'), DEFAULTS.boardFlipped),
  };
}

export function saveSetting(key, value) {
  if (!(key in DEFAULTS)) return;
  writeRaw(key, value);
}

export { DEFAULTS };
