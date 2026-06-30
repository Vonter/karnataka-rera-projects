<script lang="ts">
	import Fuse from 'fuse.js';
	import { goto } from '$app/navigation';
	import { base } from '$app/paths';
	import { loadTable, type TableRow } from '$lib/data';
	import { formatDate } from '$lib/format';

	interface SearchRow extends TableRow {
		date_str: string;
	}

	const PAGE_SIZE = 60;

	let rows = $state<SearchRow[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let query = $state('');
	let visibleCount = $state(PAGE_SIZE);

	let fuse = $state<Fuse<SearchRow> | null>(null);

	type SortKey = 'reg_number' | 'project_name' | 'promoter_name' | 'registration_date';
	let sortKey = $state<SortKey | null>(null);
	let sortDir = $state<'asc' | 'desc'>('asc');

	function sortBy(key: SortKey) {
		if (sortKey === key) {
			sortDir = sortDir === 'asc' ? 'desc' : 'asc';
		} else {
			sortKey = key;
			sortDir = key === 'registration_date' ? 'desc' : 'asc';
		}
	}

	$effect(() => {
		loadTable()
			.then((data) => {
				rows = data.map((r) => ({ ...r, date_str: formatDate(r.registration_date) }));
				fuse = new Fuse(rows, {
					keys: ['reg_number', 'project_name', 'promoter_name', 'date_str'],
					threshold: 0.35,
					ignoreLocation: true
				});
			})
			.catch((e) => (error = e instanceof Error ? e.message : String(e)))
			.finally(() => (loading = false));
	});

	const filtered = $derived.by<SearchRow[]>(() => {
		const q = query.trim();
		if (!q || !fuse) return rows;
		return fuse.search(q).map((r) => r.item);
	});

	const results = $derived.by<SearchRow[]>(() => {
		if (!sortKey) return filtered;
		const key = sortKey;
		const dir = sortDir === 'asc' ? 1 : -1;
		return [...filtered].sort((a, b) => {
			let cmp: number;
			if (key === 'registration_date') {
				cmp = (a.registration_date?.getTime() ?? 0) - (b.registration_date?.getTime() ?? 0);
			} else {
				cmp = a[key].localeCompare(b[key], 'en', { numeric: true, sensitivity: 'base' });
			}
			return cmp * dir;
		});
	});

	// Reset the window whenever the query changes.
	$effect(() => {
		query;
		visibleCount = PAGE_SIZE;
	});

	const visible = $derived(results.slice(0, visibleCount));

	function open(row: TableRow) {
		goto(`${base}/project/${row.project_id}`);
	}

	function observe(node: HTMLElement) {
		const io = new IntersectionObserver((entries) => {
			if (entries[0].isIntersecting && visibleCount < results.length) {
				visibleCount = Math.min(visibleCount + PAGE_SIZE, results.length);
			}
		});
		io.observe(node);
		return { destroy: () => io.disconnect() };
	}
</script>

<div class="space-y-4">
	<div>
		<p class="mt-1 text-sm text-slate-500">
			Search {rows.length.toLocaleString('en-IN')} RERA-registered projects by registration number,
			project, promoter or date.
		</p>
	</div>

	<div class="sticky top-[57px] z-10 -mx-4 bg-slate-50 px-4 py-2">
		<div class="relative">
			<svg
				class="pointer-events-none absolute top-1/2 left-3 h-5 w-5 -translate-y-1/2 text-slate-400"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2"
			>
				<circle cx="11" cy="11" r="7" />
				<line x1="21" y1="21" x2="16.65" y2="16.65" />
			</svg>
			<input
				type="search"
				bind:value={query}
				placeholder="Search projects…"
				class="w-full rounded-xl border border-slate-200 bg-white py-3 pr-4 pl-10 text-base shadow-sm outline-none focus:border-sky-400 focus:ring-2 focus:ring-sky-100"
			/>
		</div>
	</div>

	{#if loading}
		<div class="py-16 text-center text-slate-500">
			<div
				class="mx-auto mb-3 h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-sky-500"
			></div>
			Loading dataset…
		</div>
	{:else if error}
		<div class="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
			Failed to load data: {error}
		</div>
	{:else}
		<p class="text-xs text-slate-400">
			{results.length.toLocaleString('en-IN')}
			{results.length === 1 ? 'result' : 'results'}
		</p>

		<div class="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
			<div
				class="hidden grid-cols-[minmax(0,1.6fr)_minmax(0,1.4fr)_minmax(0,2fr)_7rem] gap-4 border-b border-slate-200 bg-slate-50 px-4 py-2.5 text-xs font-semibold tracking-wide text-slate-500 uppercase sm:grid"
			>
				{#snippet header(key: SortKey, label: string, alignEnd = false)}
					<button
						type="button"
						onclick={() => sortBy(key)}
						class="group flex cursor-pointer items-center gap-1 uppercase transition-colors hover:text-slate-800 {alignEnd
							? 'justify-end'
							: ''} {sortKey === key ? 'text-sky-600' : ''}"
						aria-label="Sort by {label}"
					>
						<span>{label}</span>
						<svg
							class="h-3.5 w-3.5 shrink-0 transition-opacity {sortKey === key
								? 'opacity-100'
								: 'opacity-0 group-hover:opacity-40'}"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2.5"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							{#if sortKey === key && sortDir === 'asc'}
								<polyline points="18 15 12 9 6 15" />
							{:else}
								<polyline points="6 9 12 15 18 9" />
							{/if}
						</svg>
					</button>
				{/snippet}
				{@render header('reg_number', 'Reg. Number')}
				{@render header('project_name', 'Project')}
				{@render header('promoter_name', 'Promoter')}
				{@render header('registration_date', 'Registered', true)}
			</div>

			<ul class="divide-y divide-slate-100">
				{#each visible as row (row.project_id)}
					<li>
						<button
							type="button"
							onclick={() => open(row)}
							class="group grid w-full cursor-pointer grid-cols-1 gap-1 px-4 py-3 text-left transition-colors hover:bg-sky-50 focus:bg-sky-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-300 focus-visible:ring-inset sm:grid-cols-[minmax(0,1.6fr)_minmax(0,1.4fr)_minmax(0,2fr)_7rem] sm:items-center sm:gap-4"
						>
							<div
								class="order-2 font-mono text-xs break-all text-slate-500 group-hover:text-slate-700 sm:order-1 sm:text-sm sm:text-slate-700"
							>
								{row.reg_number}
							</div>
							<div
								class="order-1 font-medium text-slate-900 group-hover:text-sky-700 sm:order-2"
							>
								{row.project_name}
							</div>
							<div class="order-3 text-sm text-slate-600">{row.promoter_name}</div>
							<div
								class="order-4 flex items-center gap-1.5 text-xs text-slate-500 sm:justify-end sm:text-sm"
							>
								{row.date_str}
								<svg
									class="h-4 w-4 shrink-0 text-slate-300 transition-all group-hover:translate-x-0.5 group-hover:text-sky-500"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
									aria-hidden="true"
								>
									<polyline points="9 18 15 12 9 6" />
								</svg>
							</div>
						</button>
					</li>
				{/each}
			</ul>

			{#if visible.length === 0}
				<div class="px-4 py-12 text-center text-sm text-slate-400">No matching projects.</div>
			{/if}

			{#if visibleCount < results.length}
				<div use:observe class="px-4 py-4 text-center text-xs text-slate-400">Loading more…</div>
			{/if}
		</div>
	{/if}
</div>
