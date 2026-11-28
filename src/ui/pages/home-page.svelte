<script>
  import PageShell from '../layout/page-shell.svelte';
  import { KEY_BINDINGS } from '../../contracts/controls.js';
  import { readCameraMode, writeCameraMode } from '../lib/camera-mode-store.js';
  import { readControlPreset, writeControlPreset } from '../lib/control-preset-store.js';
  import { formatDistance } from '../lib/format.js';
  import { keyName } from '../lib/key-label.js';
  import { CAMERA_NAMES, PRESET_NAMES } from '../lib/hud-view.js';
  import { pageHref, playHref } from '../lib/route.js';

  /**
   * @type {{
   *   vehicles: ReadonlyArray<import('../../contracts/vehicle.js').VehicleInfo>,
   *   maps: import('../lib/catalog.js').MapsState,
   *   camera?: import('../../game/camera-control.js').CameraControl | null,
   * }}
   */
  let { vehicles, maps, camera = null } = $props();

  let vehicleId = $state(/** @type {string | null} */ (null));
  let mapId = $state(/** @type {string | null} */ (null));
  let preset = $state(readControlPreset());
  /** Run mode; not stored, so every visit starts on Chấm điểm. */
  let mode = $state(/** @type {import('../../contracts/hud.js').RunMode} */ ('scored'));

  /** Run modes with what each one does. */
  const MODES = /** @type {const} */ ([
    { id: 'scored', name: 'Chấm điểm', hint: 'lái từ xuất phát tới đích, có giới hạn thời gian, chấm trên thang 10' },
    { id: 'free', name: 'Lái tự do', hint: 'không lộ trình, không giới hạn thời gian, không tính điểm; lỗi vẫn được báo' },
  ]);

  /** Preset choices with what each one does. */
  const PRESETS = /** @type {const} */ ([
    { id: 'simple', hint: 'số tự động, một phanh, xi nhan tự tắt sau khi rẽ' },
    { id: 'real', hint: 'số tay, hai phanh riêng, xi nhan tắt bằng tay' },
  ]);

  const cameraKey = keyName(KEY_BINDINGS.find((b) => b.action === 'camera')?.keys[0] ?? '');
  let cameraMode = $state(readCameraMode());
  $effect(() =>
    camera?.subscribe((mode) => {
      cameraMode = mode;
    }),
  );

  /** Camera choices with what each one shows. */
  const CAMERAS = /** @type {const} */ ([
    { id: 'chase', hint: 'nhìn từ phía sau, thấy cả xe và xe bên cạnh' },
    { id: 'cockpit', hint: 'nhìn từ ghế lái, thấy đường phía trước rõ nhất' },
  ]);

  /** @param {import('../../contracts/controls.js').CameraMode} id Chosen camera mode. */
  function chooseCamera(id) {
    cameraMode = id;
    if (camera) camera.set(id);
    else if (!writeCameraMode(id)) console.warn('The camera mode could not be saved; it applies to this visit only');
  }

  /** @param {import('../../contracts/controls.js').ControlPreset} id Chosen preset. */
  function choosePreset(id) {
    preset = id;
    if (!writeControlPreset(id)) console.warn('The control preset could not be saved; it applies to this visit only');
  }

  const chosenVehicle = $derived(vehicleId ?? vehicles[0]?.id ?? null);
  const chosenMap = $derived(mapId ?? (maps.status === 'ready' ? (maps.entries[0]?.id ?? null) : null));
  /** The endless map plays in Lái tự do only, so the mode picker shows that while it is chosen. */
  const freeOnly = $derived(maps.status === 'ready' && maps.entries.some((m) => m.id === chosenMap && m.kind === 'endless'));
  const runMode = $derived(freeOnly ? 'free' : mode);
  const startHref = $derived(chosenVehicle && chosenMap ? playHref(chosenMap, chosenVehicle, runMode) : null);

  /** Badge of each map kind. */
  const KIND_NAMES = /** @type {const} */ ({ tutorial: 'bài tập', osm: 'bản đồ mô phỏng', endless: 'phố vô tận' });
</script>

<PageShell>
  <section class="mb-8">
    <h1 class="text-3xl font-bold">Lái sao cho đúng</h1>
    <p class="mt-2 text-stone-700">
      Lái xe từ điểm xuất phát tới đích và nhận điểm trên thang 10. Mỗi lỗi vi phạm hiện mức phạt theo
      Nghị định 168/2024/NĐ-CP kèm trích dẫn. Muốn đi dạo tự do thì chọn chế độ Lái tự do: không lộ
      trình, không giới hạn thời gian, không tính điểm, nhưng lỗi vẫn được báo.
    </p>
    <p class="mt-2 text-sm text-stone-600" data-testid="home-disclaimer">
      Kết quả chỉ để tham khảo, không phải tư vấn pháp lý.
      <a class="text-police-700 underline hover:text-police-900" href={pageHref('disclaimer')}>Đọc thêm</a>
    </p>
  </section>

  <div class="grid gap-8 md:grid-cols-2">
    <section>
      <h2 class="mb-3 text-xl font-semibold">Chọn phương tiện</h2>
      <div class="grid gap-2" role="radiogroup" aria-label="Phương tiện">
        {#each vehicles as vehicle (vehicle.id)}
          <label
            class="flex cursor-pointer items-center gap-3 rounded-lg border p-3 {chosenVehicle === vehicle.id
              ? 'border-police-500 bg-police-50'
              : 'border-stone-300 bg-white hover:border-police-300'}"
          >
            <input
              class="accent-police-600"
              type="radio"
              name="vehicle"
              value={vehicle.id}
              checked={chosenVehicle === vehicle.id}
              onchange={() => (vehicleId = vehicle.id)}
              data-testid="vehicle-{vehicle.id}"
            />
            <span>{vehicle.name.vi}</span>
          </label>
        {/each}
      </div>

      <h2 class="mb-3 mt-6 text-xl font-semibold">Điều khiển</h2>
      <div class="grid gap-2" role="radiogroup" aria-label="Kiểu điều khiển">
        {#each PRESETS as option (option.id)}
          <label
            class="flex cursor-pointer items-center gap-3 rounded-lg border p-3 {preset === option.id
              ? 'border-police-500 bg-police-50'
              : 'border-stone-300 bg-white hover:border-police-300'}"
          >
            <input
              class="accent-police-600"
              type="radio"
              name="control-preset"
              value={option.id}
              checked={preset === option.id}
              onchange={() => choosePreset(option.id)}
              data-testid="preset-{option.id}"
            />
            <span>
              <span class="font-medium">{PRESET_NAMES[option.id]}</span>
              <span class="block text-sm text-stone-600">{option.hint}</span>
            </span>
          </label>
        {/each}
      </div>

      <h2 class="mb-3 mt-6 text-xl font-semibold">Góc nhìn</h2>
      <div class="grid gap-2" role="radiogroup" aria-label="Góc nhìn">
        {#each CAMERAS as option (option.id)}
          <label
            class="flex cursor-pointer items-center gap-3 rounded-lg border p-3 {cameraMode === option.id
              ? 'border-police-500 bg-police-50'
              : 'border-stone-300 bg-white hover:border-police-300'}"
          >
            <input
              class="accent-police-600"
              type="radio"
              name="camera-mode"
              value={option.id}
              checked={cameraMode === option.id}
              onchange={() => chooseCamera(option.id)}
              data-testid="camera-{option.id}"
            />
            <span>
              <span class="font-medium">{CAMERA_NAMES[option.id]}</span>
              <span class="block text-sm text-stone-600">{option.hint}</span>
            </span>
          </label>
        {/each}
      </div>
      <p class="mt-2 text-sm text-stone-600">Đổi được cả khi đang lái, bằng phím {cameraKey} hoặc nút Góc nhìn.</p>
    </section>

    <section>
      <h2 class="mb-3 text-xl font-semibold">Chọn bản đồ</h2>
      {#if maps.status === 'loading'}
        <p class="text-stone-600">Đang tải danh sách bản đồ…</p>
      {:else if maps.status === 'error'}
        <p class="text-kepi-600" data-testid="maps-error">Không tải được danh sách bản đồ. {maps.message}</p>
      {:else if maps.entries.length === 0}
        <p class="text-stone-600">Chưa có bản đồ nào.</p>
      {:else}
        <div class="grid gap-2" role="radiogroup" aria-label="Bản đồ">
          {#each maps.entries as entry (entry.id)}
            <label
              class="flex cursor-pointer items-center gap-3 rounded-lg border p-3 {chosenMap === entry.id
                ? 'border-police-500 bg-police-50'
                : 'border-stone-300 bg-white hover:border-police-300'}"
            >
              <input
                class="accent-police-600"
                type="radio"
                name="map"
                value={entry.id}
                checked={chosenMap === entry.id}
                onchange={() => (mapId = entry.id)}
                data-testid="map-{entry.id}"
              />
              <span class="flex-1">{entry.name.vi}</span>
              {#if entry.kind !== 'endless'}
                <span class="text-xs text-stone-600">{formatDistance(entry.lengthM)}</span>
              {/if}
              <span class="rounded bg-stone-100 px-2 py-0.5 text-xs text-stone-700">{KIND_NAMES[entry.kind]}</span>
            </label>
          {/each}
        </div>
      {/if}
    </section>
  </div>

  <section class="mt-8 max-w-2xl">
    <h2 class="mb-3 text-xl font-semibold">Chế độ</h2>
    <div class="grid gap-2 md:grid-cols-2" role="radiogroup" aria-label="Chế độ">
      {#each MODES as option (option.id)}
        {@const locked = freeOnly && option.id !== 'free'}
        <label
          class="flex items-center gap-3 rounded-lg border p-3 {runMode === option.id
            ? 'border-police-500 bg-police-50'
            : locked
              ? 'cursor-not-allowed border-stone-200 bg-stone-50 text-stone-500'
              : 'cursor-pointer border-stone-300 bg-white hover:border-police-300'}"
        >
          <input
            class="accent-police-600"
            type="radio"
            name="run-mode"
            value={option.id}
            checked={runMode === option.id}
            disabled={locked}
            onchange={() => (mode = option.id)}
            data-testid="mode-{option.id}"
          />
          <span>
            <span class="font-medium">{option.name}</span>
            <span class="block text-sm text-stone-600">{option.hint}</span>
          </span>
        </label>
      {/each}
    </div>
    {#if freeOnly}
      <p class="mt-2 text-sm text-stone-600" data-testid="mode-free-only">Phố vô tận chỉ có chế độ Lái tự do.</p>
    {/if}
  </section>

  <div class="mt-6">
    {#if startHref}
      <a
        class="inline-block rounded-lg bg-police-500 text-stone-900 hover:bg-police-400 px-6 py-3 text-lg font-semibold shadow-sm"
        href={startHref}
        data-testid="start-button">Bắt đầu</a
      >
    {:else}
      <span class="inline-block cursor-not-allowed rounded-lg bg-stone-200 px-6 py-3 text-lg text-stone-600" aria-disabled="true">
        Bắt đầu
      </span>
    {/if}
  </div>

  <section class="mt-10">
    <h2 class="mb-3 text-xl font-semibold">Phím điều khiển</h2>
    <table class="w-full max-w-2xl text-sm" data-testid="key-help">
      <tbody>
        {#each KEY_BINDINGS as binding (binding.action)}
          <tr class="border-b border-stone-200">
            <td class="py-1 pr-4">
              {#each binding.keys as key (key)}
                <kbd class="mr-1 rounded border border-stone-300 bg-stone-100 text-stone-800 px-1.5 py-0.5 font-mono text-xs">{keyName(key)}</kbd>
              {/each}
            </td>
            <td class="py-1 text-stone-700">{binding.label.vi}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </section>
</PageShell>
