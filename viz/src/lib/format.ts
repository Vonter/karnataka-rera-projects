const inr = new Intl.NumberFormat('en-IN', {
	style: 'currency',
	currency: 'INR',
	maximumFractionDigits: 0
});
const num = new Intl.NumberFormat('en-IN');

export function isEmpty(value: unknown): boolean {
	return (
		value === null ||
		value === undefined ||
		value === '' ||
		(typeof value === 'number' && Number.isNaN(value))
	);
}

export function formatDate(value: unknown): string {
	if (value instanceof Date) {
		return value.toLocaleDateString('en-GB', {
			day: '2-digit',
			month: 'short',
			year: 'numeric'
		});
	}
	return value == null ? '' : String(value);
}

export function humanize(key: string): string {
	return key
		.replace(/_link$/, '')
		.replace(/_/g, ' ')
		.replace(/\bsqm\b/gi, 'sq m')
		.replace(/\binr\b/gi, 'INR')
		.replace(/\bpct\b/gi, '%')
		.replace(/\b\w/g, (c) => c.toUpperCase())
		.trim();
}

/** Label a document key: drop the doc_/promoter_ prefix and trailing Annexure N, keep original case. */
export function docLabel(key: string): string {
	const base = key.replace(/_link$/, '');
	const bare = base.match(/^doc_(\d+)$/);
	if (bare) return `Document ${bare[1]}`;
	return base
		.replace(/^(?:doc|promoter)_/, '')
		.replace(/_annexure_\d+$/, '')
		.replace(/_/g, ' ')
		.trim();
}

function isCurrencyKey(key: string): boolean {
	return /(cost|amount|_inr|price)/.test(key) && !/sqm|sq_m/.test(key);
}

export type Cell = { kind: 'text' | 'link'; text: string; href?: string };

/** Format a single scalar value into a displayable cell, using the column name for hints. */
export function formatCell(key: string, value: unknown): Cell {
	if (isEmpty(value)) return { kind: 'text', text: '—' };

	if (key.endsWith('_link') || /^https?:\/\//.test(String(value))) {
		return { kind: 'link', text: 'Open', href: String(value) };
	}
	if (value instanceof Date) {
		return { kind: 'text', text: formatDate(value) };
	}
	if (typeof value === 'boolean') {
		return { kind: 'text', text: value ? 'Yes' : 'No' };
	}
	if (typeof value === 'number') {
		if (/sqm|sq_m/.test(key)) return { kind: 'text', text: `${num.format(value)} m²` };
		if (isCurrencyKey(key)) return { kind: 'text', text: inr.format(value) };
		if (key === 'latitude' || key === 'longitude') return { kind: 'text', text: String(value) };
		return { kind: 'text', text: num.format(value) };
	}
	const str = String(value).trim();
	if (key.endsWith('_pct') && /^\d+(\.\d+)?$/.test(str)) {
		return { kind: 'text', text: `${str}%` };
	}
	if (/^\d+(\.\d+)?$/.test(str)) {
		const n = Number(str);
		if (/sqm|sq_m/.test(key)) return { kind: 'text', text: `${num.format(n)} m²` };
		if (isCurrencyKey(key)) return { kind: 'text', text: inr.format(n) };
	}
	return { kind: 'text', text: str };
}

/** Parse a JSON column that may already be a decoded object/array, or a JSON string. */
export function parseJson<T = unknown>(value: unknown): T | null {
	if (isEmpty(value)) return null;
	if (typeof value === 'string') {
		try {
			return JSON.parse(value) as T;
		} catch {
			return null;
		}
	}
	return value as T;
}
