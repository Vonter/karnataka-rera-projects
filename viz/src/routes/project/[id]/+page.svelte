<script lang="ts">
	import { page } from '$app/state';
	import { base } from '$app/paths';
	import { loadProject, type ProjectRecord } from '$lib/data';
	import { formatCell, isEmpty, parseJson } from '$lib/format';
	import { HEADER_FIELDS, SECTIONS, type ScalarSection } from '$lib/sections';
	import ArrayTable from '$lib/ArrayTable.svelte';
	import DocList from '$lib/DocList.svelte';

	const id = $derived(page.params.id ?? '');

	let record = $state<ProjectRecord | null>(null);
	let loading = $state(true);
	let error = $state<string | null>(null);

	$effect(() => {
		const current = id;
		loading = true;
		error = null;
		record = null;
		loadProject(current)
			.then((r) => {
				if (current !== id) return;
				record = r;
			})
			.catch((e) => (error = e instanceof Error ? e.message : String(e)))
			.finally(() => {
				if (current === id) loading = false;
			});
	});

	function scalarEntries(section: ScalarSection, r: ProjectRecord) {
		return section.fields
			.filter((f) => !isEmpty(r[f.key]))
			.map((f) => ({ label: f.label, ...formatCell(f.key, r[f.key]) }));
	}

	const headerFacts = $derived.by(() => {
		if (!record) return [];
		return HEADER_FIELDS.filter((f) => !isEmpty(record![f.key])).map((f) => ({
			label: f.label,
			...formatCell(f.key, record![f.key])
		}));
	});
</script>

<a
	href="{base}/"
	class="inline-flex items-center gap-1 text-sm text-sky-600 hover:underline"
>
	← Back to projects
</a>

{#if loading}
	<div class="py-16 text-center text-slate-500">
		<div
			class="mx-auto mb-3 h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-sky-500"
		></div>
		Loading project…
	</div>
{:else if error}
	<div class="mt-6 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
		Failed to load project: {error}
	</div>
{:else if !record}
	<div class="mt-6 rounded-lg border border-slate-200 bg-white p-6 text-center text-slate-500">
		Project not found.
	</div>
{:else}
	{@const r = record}
	<div class="mt-4 space-y-6">
		<!-- Header -->
		<div class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
			<div class="flex flex-wrap items-center gap-2">
				{#if !isEmpty(r.status)}
					<span
						class="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-100"
						>{r.status}</span
					>
				{/if}
				{#if !isEmpty(r.project_type)}
					<span class="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600"
						>{r.project_type}</span
					>
				{/if}
			</div>
			<h1 class="mt-2 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
				{r.project_name_full || r.project_name}
			</h1>
			<p class="mt-1 text-sm text-slate-500">
				{r.promoter_name}{#if !isEmpty(r.district)} · {r.district}{/if}
			</p>
			<p class="mt-1 font-mono text-xs break-all text-slate-400">{r.reg_number}</p>

			{#if headerFacts.length}
				<dl class="mt-5 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
					{#each headerFacts as fact (fact.label)}
						<div>
							<dt class="text-xs tracking-wide text-slate-400 uppercase">{fact.label}</dt>
							<dd class="mt-0.5 text-sm font-medium text-slate-800">
								{#if fact.kind === 'link'}
									<a
										class="text-sky-600 hover:underline"
										href={fact.href}
										target="_blank"
										rel="noopener noreferrer">{fact.text}</a
									>
								{:else}
									{fact.text}
								{/if}
							</dd>
						</div>
					{/each}
				</dl>
			{/if}
		</div>

		<!-- Sections -->
		{#each SECTIONS as section (section.title)}
			{#if section.kind === 'scalar'}
				{@const entries = scalarEntries(section, r)}
				{#if entries.length}
					<section class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
						<h2 class="mb-3 text-lg font-semibold text-slate-900">{section.title}</h2>
						<dl class="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
							{#each entries as entry (entry.label)}
								<div
									class="flex flex-col gap-0.5 border-b border-slate-100 py-2 sm:flex-row sm:gap-4 sm:py-2.5"
								>
									<dt class="text-sm text-slate-500 sm:w-2/5">{entry.label}</dt>
									<dd class="text-sm break-words text-slate-800 sm:w-3/5">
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
					</section>
				{/if}
			{:else if section.kind === 'array'}
				{@const items = parseJson<Record<string, unknown>[]>(r[section.key])}
				{#if items && Array.isArray(items) && items.length}
					<section class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
						<h2 class="mb-3 text-lg font-semibold text-slate-900">{section.title}</h2>
						<ArrayTable {items} />
					</section>
				{/if}
			{:else}
				{@const data = parseJson<Record<string, unknown>>(r[section.key])}
				{#if data && !Array.isArray(data) && Object.keys(data).length}
					<section class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
						<h2 class="mb-3 text-lg font-semibold text-slate-900">{section.title}</h2>
						<DocList {data} />
					</section>
				{/if}
			{/if}
		{/each}
	</div>
{/if}
