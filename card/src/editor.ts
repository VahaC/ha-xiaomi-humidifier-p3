import { LitElement, css, html, nothing } from 'lit';
import { property, state } from 'lit/decorators.js';
import { type Key, localize } from './localize';
import { PLATFORM, tidyConfig } from './logic';
import type { CardConfig, HomeAssistant } from './types';

export const EDITOR_TAG = 'xiaomi-humidifier-p3-card-editor';

export class XiaomiHumidifierP3CardEditor extends LitElement {
  static styles = css`
    ha-form {
      display: block;
    }
  `;

  @property({ attribute: false }) hass?: HomeAssistant;
  @state() private _config?: CardConfig;

  private _schema?: unknown[];
  private _schemaLanguage?: string;

  setConfig(config: CardConfig): void {
    this._config = config;
  }

  private get _language(): string {
    return this.hass?.locale?.language ?? this.hass?.language ?? 'en';
  }

  private _t(key: Key): string {
    return localize(key, this._language);
  }

  private _buildSchema(): unknown[] {
    if (this._schema && this._schemaLanguage === this._language) return this._schema;
    this._schemaLanguage = this._language;
    this._schema = [
      {
        name: 'entity',
        required: true,
        selector: { entity: { filter: { domain: 'humidifier', integration: PLATFORM } } },
      },
      {
        name: '',
        type: 'grid',
        schema: [
          { name: 'name', selector: { text: {} } },
          {
            name: 'layout',
            selector: {
              select: {
                mode: 'dropdown',
                options: [
                  { value: 'ring', label: this._t('ed_layout_ring') },
                  { value: 'compact', label: this._t('ed_layout_compact') },
                  { value: 'tank', label: this._t('ed_layout_tank') },
                ],
              },
            },
          },
        ],
      },
      { name: 'filter_warning', selector: { number: { min: 0, max: 100, step: 1, mode: 'box' } } },
    ];
    return this._schema;
  }

  private _computeLabel = (field: { name: string }): string => (field.name ? this._t(`ed_${field.name}` as Key) : '');

  private _valueChanged(ev: CustomEvent): void {
    ev.stopPropagation();
    const config = tidyConfig(ev.detail.value ?? {});
    this._config = config;
    this.dispatchEvent(new CustomEvent('config-changed', { detail: { config }, bubbles: true, composed: true }));
  }

  protected render() {
    if (!this.hass || !this._config) return nothing;
    return html`
      <ha-form
        .hass=${this.hass}
        .data=${{ layout: 'ring', ...this._config }}
        .schema=${this._buildSchema()}
        .computeLabel=${this._computeLabel}
        @value-changed=${this._valueChanged}
      ></ha-form>
    `;
  }
}

if (!customElements.get(EDITOR_TAG)) {
  customElements.define(EDITOR_TAG, XiaomiHumidifierP3CardEditor);
}
