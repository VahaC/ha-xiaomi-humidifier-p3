// Entry point: registers the card, its editor and the card-picker entry.
import { XiaomiHumidifierP3Card } from './card';
import { EDITOR_TAG } from './editor';
import { localize } from './localize';
import { pickEntity } from './logic';
import type { CardConfig, HomeAssistant } from './types';

export const CARD_TAG = 'xiaomi-humidifier-p3-card';
// Kept equal to the integration's manifest version (tests/test_versions.py checks it).
export const CARD_VERSION = "0.1.0";

class RegisteredCard extends XiaomiHumidifierP3Card {
  static getConfigElement(): HTMLElement {
    return document.createElement(EDITOR_TAG);
  }

  /** A new card starts with the humidifier of the integration. */
  static getStubConfig(hass: HomeAssistant): Partial<CardConfig> {
    return { entity: pickEntity(hass), layout: 'ring' };
  }
}

if (!customElements.get(CARD_TAG)) {
  customElements.define(CARD_TAG, RegisteredCard);
}

declare global {
  interface Window {
    customCards?: Array<Record<string, unknown>>;
  }
}

window.customCards = window.customCards ?? [];
if (!window.customCards.some((card) => card.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: localize('card_name'),
    description: localize('card_description'),
    preview: true,
    documentationURL: 'https://github.com/VahaC/ha-xiaomi-humidifier-p3#card',
  });
}

console.info(
  `%c XIAOMI-HUMIDIFIER-P3-CARD %c ${CARD_VERSION} `,
  'color:#fff;background:#2196f3;font-weight:700',
  'color:#2196f3',
);
