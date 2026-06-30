<script lang="ts">
	import { formatCell, humanize, isEmpty } from './format';

	let { items }: { items: Record<string, unknown>[] } = $props();

	interface Column {
		key: string;
		label: string;
		linkKey?: string; // companion `${key}_link` used to make the cell a link
		isLink?: boolean; // the column value is itself a link
	}

	const columns = $derived.by<Column[]>(() => {
		const seen = new Set<string>();
		const ordered: string[] = [];
		for (const item of items) {
			for (const key of Object.keys(item)) {
				if (!seen.has(key)) {
					seen.add(key);
					ordered.push(key);
				}
			}
		}
		const dataKeys = ordered.filter((k) => !k.endsWith('_link'));
		const linkKeys = ordered.filter((k) => k.endsWith('_link'));

		const cols: Column[] = dataKeys.map((key) => {
			const linkKey = `${key}_link`;
			return {
				key,
				label: humanize(key),
				linkKey: seen.has(linkKey) ? linkKey : undefined
			};
		});
		for (const linkKey of linkKeys) {
			const base = linkKey.slice(0, -5);
			if (!seen.has(base)) {
				cols.push({ key: linkKey, label: humanize(base) || 'Link', isLink: true });
			}
		}
		return cols;
	});
</script>

<div class="overflow-x-auto rounded-lg border border-slate-200">
	<table class="w-full border-collapse text-sm">
		<thead>
			<tr class="bg-slate-50 text-left text-xs tracking-wide text-slate-500 uppercase">
				{#each columns as col (col.key)}
					<th class="px-3 py-2 font-medium whitespace-nowrap">{col.label}</th>
				{/each}
			</tr>
		</thead>
		<tbody>
			{#each items as item, i (i)}
				<tr class="border-t border-slate-100 align-top even:bg-slate-50/40">
					{#each columns as col (col.key)}
						<td class="px-3 py-2">
							{#if col.isLink}
								{#if !isEmpty(item[col.key])}
									<a
										class="text-sky-600 hover:underline"
										href={String(item[col.key])}
										target="_blank"
										rel="noopener noreferrer">Open ↗</a
									>
								{:else}
									<span class="text-slate-400">—</span>
								{/if}
							{:else if col.linkKey && !isEmpty(item[col.linkKey])}
								<a
									class="text-sky-600 hover:underline"
									href={String(item[col.linkKey])}
									target="_blank"
									rel="noopener noreferrer"
								>
									{isEmpty(item[col.key]) ? 'Open ↗' : String(item[col.key])}
								</a>
							{:else}
								{@const cell = formatCell(col.key, item[col.key])}
								<span class={isEmpty(item[col.key]) ? 'text-slate-400' : ''}>{cell.text}</span>
							{/if}
						</td>
					{/each}
				</tr>
			{/each}
		</tbody>
	</table>
</div>
