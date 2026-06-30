<script lang="ts">
	import { formatCell, humanize, isEmpty } from './format';

	let { data }: { data: Record<string, unknown> } = $props();

	interface Entry {
		label: string;
		kind: 'link' | 'text';
		text: string;
		href?: string;
	}

	const entries = $derived.by<Entry[]>(() => {
		const keys = Object.keys(data);
		const linkBases = new Set(
			keys.filter((k) => k.endsWith('_link')).map((k) => k.slice(0, -5))
		);
		const result: Entry[] = [];
		for (const key of keys) {
			if (isEmpty(data[key])) continue;
			if (key.endsWith('_link')) {
				const base = key.slice(0, -5);
				const filename = data[base];
				result.push({
					label: humanize(base) || 'Document',
					kind: 'link',
					text: !isEmpty(filename) ? String(filename) : 'Open ↗',
					href: String(data[key])
				});
			} else if (!linkBases.has(key)) {
				const cell = formatCell(key, data[key]);
				result.push({ label: humanize(key), ...cell });
			}
		}
		return result;
	});
</script>

<dl class="divide-y divide-slate-100 rounded-lg border border-slate-200">
	{#each entries as entry, i (i)}
		<div class="flex flex-col gap-1 px-3 py-2 sm:flex-row sm:gap-4">
			<dt class="text-sm font-medium text-slate-500 sm:w-1/2">{entry.label}</dt>
			<dd class="text-sm break-words text-slate-800 sm:w-1/2">
				{#if entry.kind === 'link'}
					<a
						class="text-sky-600 hover:underline"
						href={entry.href}
						target="_blank"
						rel="noopener noreferrer">{entry.text}</a
					>
				{:else}
					{entry.text}
				{/if}
			</dd>
		</div>
	{/each}
</dl>
