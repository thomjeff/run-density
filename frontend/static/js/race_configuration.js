/**
 * Race Configuration hub — package entry and tabs.
 * Issue #756
 */

(function () {
    const CONFIG_PATH_PREFIX = '/config';

    let packagesListData = [];
    let packagesListLoaded = false;
    let packageSortColumn = 'updated';
    let packageSortDirection = 'desc';
    let currentConfigId = null;
    let editingPackageId = null;

    function getQuery() {
        return new URLSearchParams(window.location.search);
    }

    function buildConfigUrl(configId, tab, hubView) {
        const params = new URLSearchParams();
        if (configId) params.set('config_id', configId);
        if (tab) params.set('tab', tab);
        if (!configId && hubView) params.set('view', hubView);
        const qs = params.toString();
        return CONFIG_PATH_PREFIX + (qs ? '?' + qs : '');
    }

    function getConfigId() {
        const raw = getQuery().get('config_id');
        return raw ? raw.trim() : null;
    }

    function getHubView() {
        const raw = getQuery().get('view');
        if (
            raw === 'legs' ||
            raw === 'courses' ||
            raw === 'packages' ||
            raw === 'runners' ||
            raw === 'settings'
        )
            return raw;
        return 'legs';
    }

    function getTab() {
        const raw = getQuery().get('tab');
        if (raw === 'runners') return 'runners';
        if (raw === 'junctions') return 'junctions';
        if (raw === 'clearance') return 'clearance';
        if (raw === 'legs') return 'course'; // Legs moved to global hub
        return 'course';
    }

    function eventChoiceList() {
        const raw = window.EVENT_CHOICES_FROM_SERVER || [];
        return raw.map(function (item) {
            if (typeof item === 'string') {
                return { value: item, label: item };
            }
            return {
                value: item.value || item.label,
                label: item.label || item.value,
                legacy: !!item.legacy,
            };
        });
    }

    function formatEventLabel(eventId) {
        const id = String(eventId || '').toLowerCase();
        const found = eventChoiceList().find(function (c) {
            return String(c.value).toLowerCase() === id;
        });
        return found ? found.label : id.toUpperCase();
    }

    const RESOURCE_CODE_MAX_LEN = 16;
    const EVENT_ID_MAX_LEN = 16;
    let orgSettingsResourcesDraft = [];
    let orgSettingsEventsDraft = [];
    let orgSettingsDistanceChoices = [
        { value: '5k', label: '5K' },
        { value: '10k', label: '10K' },
        { value: 'half', label: 'Half' },
        { value: 'full', label: 'Full' },
    ];
    let orgSettingsEventIdTouched = false;
    let orgSettingsReady = false;
    let orgSettingsHasSaved = false;
    let orgSettingsCleanSnapshot = '';
    let newPackageDatasets = [];
    let newPackageDatasetsLoaded = false;

    function normalizeResourceCodeInput(value) {
        let s = String(value || '')
            .trim()
            .toLowerCase()
            .replace(/[^a-z0-9_]/g, '');
        if (s.length > RESOURCE_CODE_MAX_LEN) s = s.slice(0, RESOURCE_CODE_MAX_LEN);
        return s;
    }

    function attachResourceCodeInput(el) {
        if (!el) return;
        el.setAttribute('maxlength', String(RESOURCE_CODE_MAX_LEN));
        el.addEventListener('input', function () {
            el.value = normalizeResourceCodeInput(el.value);
        });
    }

    function showOrgFieldError(id, message) {
        const el = document.getElementById(id);
        if (!el) return;
        if (message) {
            el.textContent = message;
            el.hidden = false;
        } else {
            el.textContent = '';
            el.hidden = true;
        }
    }

    function orgSettingsSnapshot() {
        const tz = document.getElementById('org-settings-timezone');
        return JSON.stringify({
            resources: orgSettingsResourcesDraft.map(function (resource) {
                return {
                    code: resource.code,
                    label: String(resource.label || '').trim(),
                };
            }),
            events: eventsPayload(),
            display_timezone: tz ? tz.value : '',
        });
    }

    function refreshOrgSettingsDirty() {
        const status = document.getElementById('org-settings-status');
        const saveBtn = document.getElementById('org-settings-save');
        if (!orgSettingsReady) return;
        if (status && status.dataset.kind === 'saving') return;
        const dirty = orgSettingsSnapshot() !== orgSettingsCleanSnapshot;
        if (saveBtn) saveBtn.disabled = !dirty;
        if (!status) return;
        if (dirty) {
            status.dataset.kind = 'dirty';
            status.textContent = 'Unsaved changes';
        } else if (orgSettingsHasSaved) {
            status.dataset.kind = 'saved';
            status.textContent = 'Saved.';
        } else {
            status.dataset.kind = 'idle';
            status.textContent = 'No changes to save';
        }
    }

    function markOrgSettingsClean() {
        orgSettingsCleanSnapshot = orgSettingsSnapshot();
        orgSettingsReady = true;
        refreshOrgSettingsDirty();
    }

    function orgSettingsField(labelText, control) {
        const wrap = document.createElement('div');
        wrap.className = 'org-settings-field';
        const caption = document.createElement('span');
        caption.className = 'org-settings-cell-label';
        caption.textContent = labelText;
        wrap.appendChild(caption);
        wrap.appendChild(control);
        return wrap;
    }

    function renderOrgSettingsResourcesList() {
        const listEl = document.getElementById('org-settings-resources-list');
        if (!listEl) return;
        listEl.innerHTML = '';
        orgSettingsResourcesDraft.forEach(function (res, i) {
            const tr = document.createElement('tr');
            const labelInput = document.createElement('input');
            labelInput.type = 'text';
            labelInput.value = res.label || '';
            labelInput.maxLength = 64;
            labelInput.setAttribute('aria-label', 'Label for ' + res.code);
            labelInput.addEventListener('input', function () {
                orgSettingsResourcesDraft[i].label = labelInput.value;
                showOrgFieldError('org-settings-resource-error', '');
                refreshOrgSettingsDirty();
            });

            const code = document.createElement('span');
            code.className = 'org-settings-id';
            code.textContent = res.code;

            const rm = document.createElement('button');
            rm.type = 'button';
            rm.className = 'course-btn';
            rm.textContent = 'Remove';
            rm.addEventListener('click', function () {
                if (orgSettingsResourcesDraft.length <= 1) {
                    showOrgFieldError(
                        'org-settings-resource-error',
                        'At least one resource type is required.'
                    );
                    return;
                }
                showOrgFieldError('org-settings-resource-error', '');
                orgSettingsResourcesDraft.splice(i, 1);
                renderOrgSettingsResourcesList();
                refreshOrgSettingsDirty();
            });

            [orgSettingsField('Label', labelInput), orgSettingsField('Code', code), rm].forEach(function (node) {
                const td = document.createElement('td');
                td.appendChild(node);
                tr.appendChild(td);
            });
            listEl.appendChild(tr);
        });
    }

    function tryAddOrgSettingsResource() {
        const codeInput = document.getElementById('org-settings-resource-code');
        const labelInput = document.getElementById('org-settings-resource-label');
        const code = normalizeResourceCodeInput(codeInput && codeInput.value);
        const label =
            (labelInput && labelInput.value.trim()) || (code ? code.toUpperCase() : '');
        if (!code || !/^[a-z]/.test(code)) {
            showOrgFieldError(
                'org-settings-resource-error',
                'Enter a resource code starting with a letter.'
            );
            return;
        }
        if (
            orgSettingsResourcesDraft.some(function (r) {
                return r.code === code;
            })
        ) {
            showOrgFieldError('org-settings-resource-error', 'Resource code already exists.');
            return;
        }
        showOrgFieldError('org-settings-resource-error', '');
        orgSettingsResourcesDraft.push({ code: code, label: label });
        if (codeInput) codeInput.value = '';
        if (labelInput) labelInput.value = '';
        renderOrgSettingsResourcesList();
        refreshOrgSettingsDirty();
    }

    function slugEventId(label) {
        let s = String(label || '')
            .trim()
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, '_')
            .replace(/^_+|_+$/g, '');
        if (s.length > EVENT_ID_MAX_LEN) {
            s = s.slice(0, EVENT_ID_MAX_LEN).replace(/_+$/g, '');
        }
        return s;
    }

    function fillEventDistanceSelect(selectEl, selected) {
        if (!selectEl) return;
        const current = String(selected || selectEl.value || '5k');
        selectEl.innerHTML = '';
        orgSettingsDistanceChoices.forEach(function (choice) {
            const opt = document.createElement('option');
            opt.value = choice.value;
            opt.textContent = choice.label || choice.value;
            if (choice.value === current) opt.selected = true;
            selectEl.appendChild(opt);
        });
        if (!selectEl.value && orgSettingsDistanceChoices.length) {
            selectEl.value = orgSettingsDistanceChoices[0].value;
        }
    }

    function renderOrgSettingsEventsList() {
        const listEl = document.getElementById('org-settings-events-list');
        if (!listEl) return;
        listEl.innerHTML = '';
        orgSettingsEventsDraft.forEach(function (event, i) {
            const tr = document.createElement('tr');
            const labelInput = document.createElement('input');
            labelInput.type = 'text';
            labelInput.value = event.label || '';
            labelInput.maxLength = 64;
            labelInput.setAttribute('aria-label', 'Label for ' + event.id);
            labelInput.addEventListener('input', function () {
                orgSettingsEventsDraft[i].label = labelInput.value;
                showOrgFieldError('org-settings-event-error', '');
                refreshOrgSettingsDirty();
            });

            const idStack = document.createElement('div');
            const idText = document.createElement('span');
            idText.className = 'org-settings-id';
            idText.textContent = event.id;
            idStack.appendChild(idText);
            if (event.legacy) {
                const note = document.createElement('span');
                note.className = 'org-settings-note';
                note.textContent = 'Hidden from new packages';
                idStack.appendChild(note);
            }

            const distanceId = String(event.distance || '');
            const distanceChoice = orgSettingsDistanceChoices.find(function (choice) {
                return choice.value === distanceId;
            });
            const distance = document.createElement('span');
            distance.className = 'org-settings-id';
            distance.textContent = distanceChoice
                ? distanceChoice.label || distanceChoice.value
                : distanceId;
            distance.setAttribute('aria-label', 'Distance for ' + event.id);

            const rm = document.createElement('button');
            rm.type = 'button';
            rm.className = 'course-btn';
            rm.textContent = 'Remove';
            rm.addEventListener('click', function () {
                if (orgSettingsEventsDraft.length <= 1) {
                    showOrgFieldError(
                        'org-settings-event-error',
                        'At least one event is required.'
                    );
                    return;
                }
                showOrgFieldError('org-settings-event-error', '');
                orgSettingsEventsDraft.splice(i, 1);
                renderOrgSettingsEventsList();
                refreshOrgSettingsDirty();
            });

            [
                orgSettingsField('Label', labelInput),
                orgSettingsField('Id', idStack),
                orgSettingsField('Distance', distance),
                rm,
            ].forEach(function (node) {
                const td = document.createElement('td');
                td.appendChild(node);
                tr.appendChild(td);
            });
            listEl.appendChild(tr);
        });
    }

    function tryAddOrgSettingsEvent() {
        const labelInput = document.getElementById('org-settings-event-label');
        const idInput = document.getElementById('org-settings-event-id');
        const distanceInput = document.getElementById('org-settings-event-distance');
        const label = labelInput ? labelInput.value.trim() : '';
        const id = slugEventId(idInput && idInput.value);
        const distance = distanceInput ? distanceInput.value : '5k';
        if (!label) {
            showOrgFieldError('org-settings-event-error', 'Enter an event label.');
            return;
        }
        if (!id || !/^[a-z0-9_]{1,16}$/.test(id)) {
            showOrgFieldError(
                'org-settings-event-error',
                'Enter an event id using lowercase letters, digits, or underscore.'
            );
            return;
        }
        if (
            orgSettingsEventsDraft.some(function (event) {
                return event.id === id;
            })
        ) {
            showOrgFieldError('org-settings-event-error', 'Event id already exists.');
            return;
        }
        showOrgFieldError('org-settings-event-error', '');
        orgSettingsEventsDraft.push({
            id: id,
            label: label,
            long_label: label,
            distance: distance,
            legacy: false,
            _origLabel: label,
        });
        if (labelInput) labelInput.value = '';
        if (idInput) idInput.value = '';
        orgSettingsEventIdTouched = false;
        renderOrgSettingsEventsList();
        refreshOrgSettingsDirty();
    }

    function syncEventChoicesFromSettings(events) {
        window.EVENT_CHOICES_FROM_SERVER = (events || []).map(function (event) {
            return {
                value: event.id,
                label: event.label || event.id,
                long_label: event.long_label || event.label || event.id,
                distance: event.distance,
                legacy: !!event.legacy,
            };
        });
        const newHost = document.getElementById('race-config-new-events');
        if (newHost) {
            renderPackageEventChoices('race-config-new-events', selectedNewPackageEvents());
        }
        const editHost = document.getElementById('race-config-edit-events');
        if (editHost && editHost.childElementCount) {
            renderPackageEventChoices('race-config-edit-events', selectedEditPackageEvents());
        }
    }

    function eventsPayload() {
        return orgSettingsEventsDraft.map(function (event) {
            const label = String(event.label || '').trim();
            const longLabel =
                event._origLabel && label !== event._origLabel
                    ? label
                    : event.long_label || label;
            return {
                id: event.id,
                label: label,
                long_label: longLabel,
                distance: event.distance,
            };
        });
    }

    function applyOrgResourcesToWorkspace(resources) {
        window.CONFIG_PACKAGE_RESOURCES = resources || [];
        document.dispatchEvent(
            new CustomEvent('package-resources-updated', {
                detail: { resources: window.CONFIG_PACKAGE_RESOURCES },
            })
        );
    }

    function fillTimezoneSelect(selectEl, choices, selected) {
        if (!selectEl) return;
        const list = Array.isArray(choices) && choices.length ? choices.slice() : [];
        const current = String(selected || '').trim();
        if (current && list.indexOf(current) < 0) list.unshift(current);
        if (!list.length) list.push('America/Halifax');
        selectEl.innerHTML = '';
        list.forEach(function (tz) {
            const opt = document.createElement('option');
            opt.value = tz;
            opt.textContent = tz;
            if (tz === current) opt.selected = true;
            selectEl.appendChild(opt);
        });
        if (!selectEl.value && list.length) selectEl.value = list[0];
    }

    async function loadOrgSettingsPanel() {
        const status = document.getElementById('org-settings-status');
        const tzSelect = document.getElementById('org-settings-timezone');
        if (status) {
            status.dataset.kind = 'loading';
            status.textContent = 'Loading…';
        }
        try {
            const resp = await fetch('/api/org/settings', { credentials: 'same-origin' });
            const data = await resp.json().catch(function () {
                return {};
            });
            if (!resp.ok) {
                throw new Error((data && data.detail) || 'Failed to load settings');
            }
            const settings = data.settings || {};
            orgSettingsResourcesDraft = (settings.resources || []).map(function (r) {
                return {
                    code: String(r.code || '').toLowerCase(),
                    label: r.label || String(r.code || '').toUpperCase(),
                };
            });
            if (!orgSettingsResourcesDraft.length) {
                orgSettingsResourcesDraft = [
                    { code: 'fpf', label: 'FPF' },
                    { code: 'yssr', label: 'YSSR' },
                    { code: 'awp', label: 'AWP' },
                    { code: 'vol', label: 'VOL' },
                ];
            }
            renderOrgSettingsResourcesList();
            orgSettingsDistanceChoices = (
                settings.distance_choices || orgSettingsDistanceChoices
            ).map(function (choice) {
                return {
                    value: choice.value || choice.id,
                    label: choice.label || choice.value || choice.id,
                };
            });
            fillEventDistanceSelect(document.getElementById('org-settings-event-distance'));
            orgSettingsEventsDraft = (settings.events || []).map(function (event) {
                return {
                    id: String(event.id || '').toLowerCase(),
                    label: event.label || event.id,
                    long_label: event.long_label || event.label || event.id,
                    distance: event.distance || '5k',
                    legacy: !!event.legacy,
                    _origLabel: event.label || event.id,
                };
            });
            renderOrgSettingsEventsList();
            fillTimezoneSelect(
                tzSelect,
                data.timezone_choices,
                settings.display_timezone || 'America/Halifax'
            );
            applyOrgResourcesToWorkspace(orgSettingsResourcesDraft);
            showOrgFieldError('org-settings-resource-error', '');
            showOrgFieldError('org-settings-event-error', '');
            markOrgSettingsClean();
        } catch (err) {
            if (status) {
                status.dataset.kind = 'error';
                status.textContent = err.message || String(err);
            }
        }
    }

    async function saveOrgSettingsPanel() {
        const status = document.getElementById('org-settings-status');
        const tzSelect = document.getElementById('org-settings-timezone');
        const saveBtn = document.getElementById('org-settings-save');
        if (
            orgSettingsEventsDraft.some(function (event) {
                return !String(event.label || '').trim();
            })
        ) {
            showOrgFieldError('org-settings-event-error', 'Enter a label for every event.');
            return;
        }
        showOrgFieldError('org-settings-event-error', '');
        showOrgFieldError('org-settings-resource-error', '');
        if (saveBtn) saveBtn.disabled = true;
        if (status) {
            status.dataset.kind = 'saving';
            status.textContent = 'Saving…';
        }
        try {
            const resp = await fetch('/api/org/settings', {
                method: 'PATCH',
                credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    resources: orgSettingsResourcesDraft.map(function (r) {
                        return { code: r.code, label: r.label || r.code.toUpperCase() };
                    }),
                    events: eventsPayload(),
                    display_timezone: tzSelect ? tzSelect.value : undefined,
                }),
            });
            const data = await resp.json().catch(function () {
                return {};
            });
            if (!resp.ok) {
                throw new Error((data && data.detail) || 'Failed to save settings');
            }
            const settings = data.settings || {};
            orgSettingsResourcesDraft = (settings.resources || orgSettingsResourcesDraft).map(
                function (r) {
                    return {
                        code: String(r.code || '').toLowerCase(),
                        label: r.label || String(r.code || '').toUpperCase(),
                    };
                }
            );
            renderOrgSettingsResourcesList();
            orgSettingsEventsDraft = (settings.events || orgSettingsEventsDraft).map(function (event) {
                return {
                    id: String(event.id || '').toLowerCase(),
                    label: event.label || event.id,
                    long_label: event.long_label || event.label || event.id,
                    distance: event.distance || '5k',
                    legacy: !!event.legacy,
                    _origLabel: event.label || event.id,
                };
            });
            renderOrgSettingsEventsList();
            syncEventChoicesFromSettings(settings.events || orgSettingsEventsDraft);
            fillTimezoneSelect(
                tzSelect,
                data.timezone_choices,
                settings.display_timezone || (tzSelect && tzSelect.value)
            );
            applyOrgResourcesToWorkspace(orgSettingsResourcesDraft);
            orgSettingsHasSaved = true;
            markOrgSettingsClean();
        } catch (err) {
            if (status) {
                status.dataset.kind = 'error';
                status.textContent = err.message || String(err);
            }
            if (saveBtn) saveBtn.disabled = false;
        }
    }

    function placeLegsPanelInHub() {
        const legsPanel = document.getElementById('config-package-legs-panel');
        const slot = document.getElementById('race-config-hub-legs-slot');
        if (legsPanel && slot && legsPanel.parentElement !== slot) {
            slot.appendChild(legsPanel);
        }
    }

    /** Modals live under the package workspace; reparent so hub Legs/Courses can open them. */
    function ensureHubModalsOnBody() {
        [
            'leg-editor-modal',
            'saved-course-modal',
            'resources-editor-modal',
            'location-editor-modal',
            'location-grid-modal',
            'location-grid-bulk-modal',
            'location-grid-unsaved-modal',
            'org-leg-library-modal',
            'run-analysis-modal',
            'package-picker-modal',
        ].forEach(function (id) {
            const el = document.getElementById(id);
            if (el && el.parentElement !== document.body) {
                document.body.appendChild(el);
            }
        });
    }

    function syncHubPageHeader(view) {
        const titleEl = document.getElementById('race-config-page-title');
        const leadEl = document.getElementById('race-config-page-lead');
        if (!titleEl || !leadEl) return;
        const copy = {
            legs: {
                title: 'Legs',
                lead: 'Shared routes and locations used by every package. Edit them here, then freeze distance recipes on Courses.',
            },
            courses: {
                title: 'Courses',
                lead: 'A course is a named frozen snapshot for one distance (e.g. 10K University). Assign courses to packages by distance.',
            },
            packages: {
                title: 'Packages',
                lead: 'Each package assigns one course per event and one runner dataset that includes every event on the package.',
            },
            runners: {
                title: 'Runners',
                lead: 'A dataset is one file per event. Import those files together. A package can use the dataset only when every package event is included.',
            },
            settings: {
                title: 'Settings',
                lead: 'Resource types, events, and display timezone for Build and Plan. Packages assemble courses and runners only.',
            },
        };
        const cfg = copy[view] || copy.legs;
        titleEl.textContent = cfg.title;
        leadEl.textContent = cfg.lead;
        document.title = cfg.title + ' - Race Density & Flow Intelligence';
    }

    function showHubView(view) {
        const packagesPanel = document.getElementById('race-config-hub-packages');
        const legsPanel = document.getElementById('race-config-hub-legs');
        const coursesPanel = document.getElementById('race-config-hub-courses');
        const runnersPanel = document.getElementById('race-config-hub-runners');
        const settingsPanel = document.getElementById('race-config-hub-settings');
        // Legacy in-page hub tabs (removed from markup; keep for safety if restored)
        document.querySelectorAll('.race-config-hub-tab').forEach(function (btn) {
            const isActive = btn.getAttribute('data-hub-view') === view;
            btn.classList.toggle('active', isActive);
            btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
        });
        if (packagesPanel) packagesPanel.style.display = view === 'packages' ? 'block' : 'none';
        if (legsPanel) legsPanel.style.display = view === 'legs' ? 'block' : 'none';
        if (coursesPanel) coursesPanel.style.display = view === 'courses' ? 'block' : 'none';
        if (runnersPanel) runnersPanel.style.display = view === 'runners' ? 'block' : 'none';
        if (settingsPanel) settingsPanel.style.display = view === 'settings' ? 'block' : 'none';
        syncHubPageHeader(view);

        if (view === 'legs') {
            placeLegsPanelInHub();
            const legsUi = document.getElementById('config-package-legs-panel');
            if (legsUi) legsUi.style.display = 'block';
            const mapContainer = document.getElementById('course-map-container');
            if (mapContainer) mapContainer.style.display = 'block';
            document.dispatchEvent(new CustomEvent('race-config-place-course-map'));
            if (window.segmentRecipes && window.segmentRecipes.onOrgLegsHubShown) {
                window.segmentRecipes.onOrgLegsHubShown();
            } else if (window.segmentRecipes && window.segmentRecipes.loadOrgLibrary) {
                window.segmentRecipes.loadOrgLibrary();
            }
            if (window.courseMappingMap) {
                setTimeout(function () {
                    window.courseMappingMap.invalidateSize();
                }, 120);
            }
        }
        if (view === 'courses') {
            document.dispatchEvent(new CustomEvent('race-config-hub-courses-shown'));
        }
        if (view === 'runners') {
            if (window.runnerDatasets && window.runnerDatasets.loadHub) {
                window.runnerDatasets.loadHub();
            }
        }
        if (view === 'settings') {
            if (!orgSettingsReady || orgSettingsSnapshot() === orgSettingsCleanSnapshot) {
                loadOrgSettingsPanel();
            }
        }
    }

    function syncConfigPackagePanels(tab) {
        const coursePanel = document.getElementById('config-package-course-panel');
        const legsPanel = document.getElementById('config-package-legs-panel');
        const legacyHeader = document.getElementById('course-legacy-draw-header');
        const isPackage = !!document.getElementById('race-config-workspace');
        if (!isPackage) return;
        if (legacyHeader) legacyHeader.style.display = 'none';
        // Legs live in the global hub — never show under a package.
        if (legsPanel) legsPanel.style.display = 'none';
        const showCourse = tab === 'course';
        if (coursePanel) coursePanel.style.display = showCourse ? 'block' : 'none';
        if (showCourse) {
            if (window.segmentRecipes && window.segmentRecipes.onCourseTabShown) {
                window.segmentRecipes.onCourseTabShown();
            } else if (window.segmentRecipes && window.segmentRecipes.load) {
                window.segmentRecipes.load();
            }
            document.dispatchEvent(new CustomEvent('race-config-course-tab-shown'));
        }
    }

    function escapeHtml(str) {
        if (str == null) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    function truncate(str, len) {
        if (!str) return '';
        const s = String(str).trim();
        return s.length <= len ? s : s.slice(0, len) + '…';
    }

    function formatSavedOn(iso) {
        if (!iso) return '—';
        try {
            const d = new Date(iso);
            const m = ('0' + (d.getMonth() + 1)).slice(-2);
            const day = ('0' + d.getDate()).slice(-2);
            const h = ('0' + d.getHours()).slice(-2);
            const min = ('0' + d.getMinutes()).slice(-2);
            return m + '-' + day + ' ' + h + ':' + min;
        } catch (e) {
            return '—';
        }
    }

    function setPageTitle(text) {
        const el = document.getElementById('race-config-page-title');
        if (el) el.textContent = text || 'Packages';
    }

    function showEntryOnly() {
        const entry = document.getElementById('race-config-entry');
        const workspace = document.getElementById('race-config-workspace');
        const pageHeader = document.querySelector('.race-config-page .page-header');
        if (entry) entry.style.display = 'block';
        if (workspace) workspace.style.display = 'none';
        if (pageHeader) pageHeader.style.display = '';
        const lead = document.getElementById('race-config-page-lead');
        if (lead) lead.style.display = '';
        ensureHubModalsOnBody();
        placeLegsPanelInHub();
        showHubView(getHubView());
    }

    function isPackageWorkspaceDirty() {
        return window.configPackageCourse && window.configPackageCourse.isDirty();
    }

    function isJunctionsDirty() {
        return !!(window.junctionsAuthoring && window.junctionsAuthoring.isDirty());
    }

    /** Confirm before leaving Junctions with unsaved edits (does not auto-save). */
    function confirmLeaveDirtyJunctions() {
        if (!isJunctionsDirty()) return true;
        return window.confirm(
            'You have unsaved junction changes. Leave without saving?\n\n' +
                'Use Save junctions to write junctions.json.'
        );
    }

    function isClearanceDirty() {
        return !!(window.clearanceAuthoring && window.clearanceAuthoring.isDirty());
    }

    function confirmLeaveDirtyClearance() {
        if (!isClearanceDirty()) return true;
        return window.confirm(
            'You have unsaved clearance changes. Leave without saving?\n\n' +
                'Use Save to write clearance_rules.json.'
        );
    }

    function showWorkspace(manifest, configId) {
        const entry = document.getElementById('race-config-entry');
        const workspace = document.getElementById('race-config-workspace');
        const pageHeader = document.querySelector('.race-config-page .page-header');

        currentConfigId = configId;
        if (entry) entry.style.display = 'none';
        if (workspace) workspace.style.display = 'block';
        if (pageHeader) pageHeader.style.display = 'none';
        const lead = document.getElementById('race-config-page-lead');
        if (lead) lead.style.display = 'none';

        const label = (manifest && manifest.label) || configId;
        setPageTitle(label);
        const description = (manifest && manifest.description) || '';
        const eventDay = (manifest && manifest.event_day) || '';

        if (window.updateConfigNavLinks) {
            window.updateConfigNavLinks(configId);
        }
        syncCourseMappingConfigId(configId);
        window.CONFIG_PACKAGE_RESOURCES = (manifest && manifest.resources) || [];
        const packageEvents = (manifest && manifest.package_events) || [];
        window.CONFIG_PACKAGE_EVENT_DAY = eventDay;
        window.CONFIG_PACKAGE_EVENTS = packageEvents;
        window.PENDING_PACKAGE_META = {
            label: label,
            description: description,
            event_day: eventDay,
            package_events: packageEvents,
        };
        if (window.syncConfigPackageDetailsCard) {
            window.syncConfigPackageDetailsCard(label, description, eventDay, packageEvents);
        }
        if (window.configPackageCourse && window.configPackageCourse.syncHeaderFromMeta) {
            window.configPackageCourse.syncHeaderFromMeta(
                label,
                description,
                eventDay,
                packageEvents
            );
            delete window.PENDING_PACKAGE_META;
        }
    }

    function setActiveTab(tab) {
        document.querySelectorAll('#config-package-details-card .subnav-tab').forEach(function (btn) {
            const isActive = btn.getAttribute('data-tab') === tab;
            btn.classList.toggle('active', isActive);
            btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
        });
        const workspacePanel = document.getElementById('race-config-tab-workspace');
        const junctionsPanel = document.getElementById('race-config-tab-junctions');
        const clearancePanel = document.getElementById('race-config-tab-clearance');
        const runnersPanel = document.getElementById('race-config-tab-runners');
        const isWorkspace = tab === 'course';
        if (workspacePanel) workspacePanel.style.display = isWorkspace ? 'block' : 'none';
        if (junctionsPanel) junctionsPanel.style.display = tab === 'junctions' ? 'block' : 'none';
        if (clearancePanel) clearancePanel.style.display = tab === 'clearance' ? 'block' : 'none';
        if (runnersPanel) runnersPanel.style.display = tab === 'runners' ? 'block' : 'none';
        syncConfigPackagePanels(tab);
        if (tab === 'runners' && window.runnerDatasets && window.runnerDatasets.loadPackagePicker) {
            window.runnerDatasets.loadPackagePicker();
        }
        if (tab === 'junctions' && window.initJunctionsAuthoring) {
            window.initJunctionsAuthoring();
        }
        if (tab === 'clearance' && window.clearanceAuthoring && window.clearanceAuthoring.load) {
            window.clearanceAuthoring.load();
        }
        if (window.SavedCoursesPanel && window.SavedCoursesPanel.refreshReadiness) {
            window.SavedCoursesPanel.refreshReadiness();
        }
    }

    function syncCourseMappingConfigId(configId) {
        var root = document.getElementById('course-mapping-root');
        if (root) {
            if (configId) root.dataset.configId = configId;
            else delete root.dataset.configId;
        }
    }

    function sortPackages(list) {
        return list.slice().sort(function (a, b) {
            let av = a[packageSortColumn];
            let bv = b[packageSortColumn];
            if (packageSortColumn === 'updated') {
                av = av ? new Date(av).getTime() : 0;
                bv = bv ? new Date(bv).getTime() : 0;
                return packageSortDirection === 'desc' ? bv - av : av - bv;
            }
            av = av != null ? String(av) : '';
            bv = bv != null ? String(bv) : '';
            return packageSortDirection === 'asc'
                ? av.localeCompare(bv)
                : bv.localeCompare(av);
        });
    }

    function renderPackageTable(selectedId) {
        const tbody = document.getElementById('race-config-list-tbody');
        if (!tbody) return;

        const sorted = sortPackages(packagesListData);
        if (sorted.length === 0) {
            tbody.innerHTML =
                '<tr><td colspan="4" class="placeholder">No packages yet. Click <strong>New package</strong> to create one.</td></tr>';
            return;
        }

        tbody.innerHTML = '';
        sorted.forEach(function (pkg) {
            const tr = document.createElement('tr');
            tr.className = 'config-row';
            tr.dataset.configId = pkg.config_id;
            if (pkg.config_id === selectedId) {
                tr.classList.add('selected');
            }
            const name = (pkg.label || pkg.config_id) + (pkg.legacy ? ' (legacy)' : '');
            tr.innerHTML =
                '<td>' +
                escapeHtml(truncate(name, 40)) +
                '</td><td>' +
                escapeHtml(truncate(pkg.description || '', 50)) +
                '</td><td>' +
                escapeHtml(formatSavedOn(pkg.updated)) +
                '</td><td style="text-align: right;"></td>';
            const actionsTd = tr.lastElementChild;
            actionsTd.className = 'course-map-action-cell';
            const ta = window.TableActions;
            if (ta) {
                actionsTd.appendChild(
                    ta.createIconButton(
                        'edit',
                        'Edit package name, day, and description',
                        function (e) {
                            e.stopPropagation();
                            openEditPackageModal(pkg.config_id);
                        }
                    )
                );
                actionsTd.appendChild(
                    ta.createIconButton(
                        'delete',
                        'Delete configuration',
                        function (e) {
                            e.stopPropagation();
                            deleteConfigPackage(pkg);
                        }
                    )
                );
            }
            tr.addEventListener('click', function () {
                window.location.href = buildConfigUrl(pkg.config_id, 'course');
            });
            if (pkg.legacy) {
                const nameCell = tr.firstElementChild;
                if (nameCell) {
                    nameCell.title = 'Older package folder without modern config.json';
                }
            }
            tbody.appendChild(tr);
        });
    }

    function closeEditPackageModal() {
        const modal = document.getElementById('race-config-edit-package-modal');
        if (modal) modal.classList.remove('open');
        editingPackageId = null;
    }

    async function openEditPackageModal(configId) {
        const modal = document.getElementById('race-config-edit-package-modal');
        const labelInput = document.getElementById('race-config-edit-label');
        const descInput = document.getElementById('race-config-edit-description');
        const dayInput = document.getElementById('race-config-edit-day');
        const eventsNote = document.getElementById('race-config-edit-events-note');
        const saveBtn = document.getElementById('race-config-edit-save');
        if (!modal || !labelInput) return;
        editingPackageId = configId;
        labelInput.value = '';
        if (descInput) descInput.value = '';
        if (dayInput) dayInput.value = '';
        if (eventsNote) eventsNote.textContent = 'Loading…';
        if (saveBtn) saveBtn.disabled = true;
        modal.classList.add('open');
        try {
            const resp = await fetch(
                '/api/config/packages/' + encodeURIComponent(configId),
                { credentials: 'same-origin' }
            );
            if (!resp.ok) throw new Error('Failed to load package');
            const data = await resp.json();
            const manifest = data.manifest || {};
            if (!data.manifest_editable) {
                renderEditPackageEventChoices([]);
                const editEvents = document.getElementById('race-config-edit-events');
                if (editEvents) {
                    editEvents.querySelectorAll('input').forEach(function (cb) {
                        cb.disabled = true;
                    });
                }
                if (eventsNote) {
                    eventsNote.textContent =
                        'Legacy package — metadata cannot be edited here.';
                }
                if (saveBtn) saveBtn.disabled = true;
            } else {
                labelInput.value = manifest.label || configId;
                if (descInput) descInput.value = manifest.description || '';
                if (dayInput) dayInput.value = manifest.event_day || '';
                const events = manifest.package_events || [];
                renderEditPackageEventChoices(events);
                if (eventsNote) {
                    eventsNote.textContent =
                        'Select at least one event (Full, Half, 10K, …).';
                }
                if (saveBtn) saveBtn.disabled = false;
            }
            labelInput.focus();
        } catch (err) {
            closeEditPackageModal();
            alert(err.message || String(err));
        }
    }

    async function deleteConfigPackage(pkg) {
        const ta = window.TableActions;
        const label = (pkg.label || pkg.config_id).trim();
        const subject = 'configuration “' + label + '”';
        if (
            ta &&
            !ta.doubleConfirmDelete({
                subject: subject,
                detail:
                    'All legs, course data, runners, and files for this package will be removed (' +
                    pkg.config_id +
                    ').',
            })
        ) {
            return;
        }
        try {
            const resp = await fetch(
                '/api/config/packages/' + encodeURIComponent(pkg.config_id),
                { method: 'DELETE', credentials: 'same-origin' }
            );
            const data = await resp.json().catch(function () {
                return {};
            });
            if (!resp.ok) {
                throw new Error(
                    (data && data.detail) || 'Failed to delete configuration'
                );
            }
            if (currentConfigId === pkg.config_id) {
                window.location.href = CONFIG_PATH_PREFIX;
                return;
            }
            await loadPackageList();
        } catch (err) {
            alert(err.message || String(err));
        }
    }

    async function saveEditPackage() {
        if (!editingPackageId) return;
        const labelInput = document.getElementById('race-config-edit-label');
        const descInput = document.getElementById('race-config-edit-description');
        const dayInput = document.getElementById('race-config-edit-day');
        const saveBtn = document.getElementById('race-config-edit-save');
        const label = labelInput && labelInput.value.trim();
        const description = descInput && descInput.value.trim();
        const eventDay = dayInput && dayInput.value.trim();
        const packageEvents = selectedEditPackageEvents();
        if (!label) {
            alert('Enter a name.');
            return;
        }
        if (!packageEvents.length) {
            alert('Select at least one event.');
            return;
        }
        if (saveBtn) saveBtn.disabled = true;
        try {
            const resp = await fetch(
                '/api/config/packages/' + encodeURIComponent(editingPackageId),
                {
                    method: 'PATCH',
                    credentials: 'same-origin',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        label: label,
                        description: description || '',
                        event_day: eventDay,
                        package_events: packageEvents,
                    }),
                }
            );
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.detail || 'Failed to save');
            closeEditPackageModal();
            if (currentConfigId === editingPackageId) {
                const m = data.manifest || {};
                const events = m.package_events || packageEvents;
                window.CONFIG_PACKAGE_EVENTS = events;
                if (window.syncConfigPackageDetailsCard) {
                    window.syncConfigPackageDetailsCard(
                        m.label || label,
                        m.description != null ? m.description : description,
                        m.event_day != null ? m.event_day : eventDay,
                        events
                    );
                }
                if (window.configPackageCourse && window.configPackageCourse.syncHeaderFromMeta) {
                    window.configPackageCourse.syncHeaderFromMeta(
                        m.label || label,
                        m.description != null ? m.description : description,
                        m.event_day != null ? m.event_day : eventDay,
                        events
                    );
                }
            }
            await loadPackageList();
        } catch (err) {
            alert(err.message || String(err));
        } finally {
            if (saveBtn) saveBtn.disabled = false;
        }
    }

    async function loadPackageList() {
        const tbody = document.getElementById('race-config-list-tbody');
        if (tbody) {
            tbody.innerHTML =
                '<tr><td colspan="4" class="placeholder">Loading packages…</td></tr>';
        }
        try {
            const resp = await fetch('/api/config/packages', { credentials: 'same-origin' });
            if (!resp.ok) throw new Error('Failed to load packages');
            const data = await resp.json();
            packagesListData = data.packages || [];
            packagesListLoaded = true;
            renderPackageTable(null);
        } catch (e) {
            console.error('Failed to load config packages', e);
            packagesListData = [];
            packagesListLoaded = true;
            if (tbody) {
                tbody.innerHTML =
                    '<tr><td colspan="4" class="placeholder">Failed to load packages.</td></tr>';
            }
        }
    }

    function selectedPackageEvents(hostSelector) {
        const packageEvents = [];
        document
            .querySelectorAll(hostSelector + ' input[type="checkbox"]:checked')
            .forEach(function (cb) {
                packageEvents.push(String(cb.value || '').toLowerCase());
            });
        return packageEvents;
    }

    function selectedNewPackageEvents() {
        return selectedPackageEvents('#race-config-new-events');
    }

    function selectedEditPackageEvents() {
        return selectedPackageEvents('#race-config-edit-events');
    }

    function renderPackageEventChoices(hostId, selectedEvents) {
        const host = document.getElementById(hostId);
        if (!host) return;
        const selected = {};
        (selectedEvents || []).forEach(function (eventId) {
            selected[String(eventId || '').toLowerCase()] = true;
        });
        host.innerHTML = '';
        eventChoiceList()
            .filter(function (choice) {
                return !choice.legacy;
            })
            .forEach(function (choice) {
                const id = hostId + '-' + choice.value;
                const label = document.createElement('label');
                const cb = document.createElement('input');
                cb.type = 'checkbox';
                cb.id = id;
                cb.value = choice.value;
                cb.name = 'package_events';
                if (selected[String(choice.value).toLowerCase()]) cb.checked = true;
                if (hostId === 'race-config-new-events') {
                    cb.addEventListener('change', renderNewPackageDatasetChoices);
                }
                label.appendChild(cb);
                label.appendChild(document.createTextNode(choice.label));
                host.appendChild(label);
            });
        if (hostId === 'race-config-new-events') {
            renderNewPackageDatasetChoices();
        }
    }

    function datasetCoversEvents(dataset, requiredEvents) {
        const have = {};
        ((dataset && dataset.events) || []).forEach(function (event) {
            have[String(event || '').toLowerCase()] = true;
        });
        if (!requiredEvents.length) return false;
        return requiredEvents.every(function (event) {
            return !!have[event];
        });
    }

    function renderNewPackageDatasetChoices() {
        const select = document.getElementById('race-config-new-runners-dataset');
        const help = document.getElementById('race-config-new-runners-help');
        if (!select) return;
        const previous = select.value;
        const required = selectedNewPackageEvents();
        select.innerHTML = '';
        const placeholder = document.createElement('option');
        placeholder.value = '';
        if (!required.length) {
            placeholder.textContent = 'Select events first…';
            select.appendChild(placeholder);
            if (help) {
                help.textContent =
                    'A package uses one dataset that includes every selected event.';
            }
            renderNewPackageCombine(required, []);
            return;
        }
        const compatible = newPackageDatasets.filter(function (row) {
            return datasetCoversEvents(row, required);
        });
        if (!newPackageDatasetsLoaded) {
            placeholder.textContent = 'Loading datasets…';
            select.appendChild(placeholder);
            return;
        }
        placeholder.textContent = compatible.length
            ? 'None yet (assign later)'
            : 'No compatible datasets';
        select.appendChild(placeholder);
        compatible.forEach(function (row) {
            const opt = document.createElement('option');
            opt.value = row.dataset_id;
            opt.textContent =
                (row.label || row.dataset_id) +
                ' (' +
                ((row.events || []).map(formatEventLabel).join(', ') || '') +
                ')';
            if (row.dataset_id === previous) opt.selected = true;
            select.appendChild(opt);
        });
        if (help) {
            help.textContent = 'A package uses one dataset that includes every selected event.';
        }
        renderNewPackageCombine(required, compatible);
    }

    function renderNewPackageCombine(required, compatible) {
        if (!window.runnerDatasets || !window.runnerDatasets.renderPartialCombine) return;
        window.runnerDatasets.renderPartialCombine(
            document.getElementById('race-config-new-runners-combine'),
            {
                required: required,
                datasets: newPackageDatasets,
                hasCompatible: compatible.length > 0,
                onCreated: async function (dataset) {
                    await loadNewPackageDatasets();
                    const select = document.getElementById('race-config-new-runners-dataset');
                    if (select && dataset && dataset.dataset_id) {
                        select.value = dataset.dataset_id;
                    }
                },
            }
        );
    }

    async function loadNewPackageDatasets() {
        try {
            const resp = await fetch('/api/org/runners', { credentials: 'same-origin' });
            const data = await resp.json().catch(function () { return {}; });
            if (!resp.ok) throw new Error(data.detail || 'Failed to load datasets');
            newPackageDatasets = data.datasets || [];
        } catch (err) {
            console.error(err);
            newPackageDatasets = [];
        }
        newPackageDatasetsLoaded = true;
        renderNewPackageDatasetChoices();
    }

    function renderNewPackageEventChoices() {
        renderPackageEventChoices('race-config-new-events', []);
    }

    function renderEditPackageEventChoices(selectedEvents) {
        renderPackageEventChoices('race-config-edit-events', selectedEvents || []);
    }

    function openNewModal() {
        const modal = document.getElementById('race-config-new-modal');
        const labelInput = document.getElementById('race-config-new-label');
        const descInput = document.getElementById('race-config-new-description');
        const dayInput = document.getElementById('race-config-new-day');
        if (labelInput) labelInput.value = '';
        if (descInput) descInput.value = '';
        if (dayInput) dayInput.value = '';
        renderNewPackageEventChoices();
        renderNewPackageDatasetChoices();
        loadNewPackageDatasets();
        if (modal) modal.classList.add('open');
        if (labelInput) labelInput.focus();
    }

    function closeNewModal() {
        const modal = document.getElementById('race-config-new-modal');
        if (modal) modal.classList.remove('open');
    }

    async function createPackage() {
        const labelInput = document.getElementById('race-config-new-label');
        const descInput = document.getElementById('race-config-new-description');
        const dayInput = document.getElementById('race-config-new-day');
        const createBtn = document.getElementById('race-config-create-btn');
        const label = labelInput && labelInput.value.trim();
        const description = descInput && descInput.value.trim();
        const eventDay = dayInput && dayInput.value.trim();
        const packageEvents = selectedNewPackageEvents();
        const datasetSelect = document.getElementById('race-config-new-runners-dataset');
        const runnersDatasetId = datasetSelect && datasetSelect.value ? datasetSelect.value.trim() : '';
        if (!label) {
            alert('Enter a name (e.g. FM 2027 Test).');
            return;
        }
        if (!eventDay) {
            alert('Select the race day for this configuration.');
            return;
        }
        if (!packageEvents.length) {
            alert('Select at least one event.');
            return;
        }
        if (createBtn) createBtn.disabled = true;
        try {
            const resp = await fetch('/api/config/packages', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                credentials: 'same-origin',
                body: JSON.stringify({
                    label: label,
                    description: description || '',
                    event_day: eventDay,
                    package_events: packageEvents,
                    runners_dataset_id: runnersDatasetId || null,
                }),
            });
            const data = await resp.json();
            if (!resp.ok) {
                throw new Error(data.detail || 'Failed to create package');
            }
            closeNewModal();
            window.location.href = buildConfigUrl(data.config_id, 'course');
        } catch (err) {
            alert(err.message || String(err));
        } finally {
            if (createBtn) createBtn.disabled = false;
        }
    }

    function bindTableSort() {
        const table = document.getElementById('race-config-list-table');
        if (!table) return;
        table.querySelectorAll('th.table-sortable').forEach(function (th) {
            th.style.cursor = 'pointer';
            th.addEventListener('click', function () {
                const col = th.getAttribute('data-sort');
                if (!col) return;
                if (packageSortColumn === col) {
                    packageSortDirection =
                        packageSortDirection === 'asc' ? 'desc' : 'asc';
                } else {
                    packageSortColumn = col;
                    packageSortDirection = col === 'updated' ? 'desc' : 'asc';
                }
                renderPackageTable(null);
            });
        });
    }

    async function initWorkspace(configId) {
        try {
            const resp = await fetch(
                '/api/config/packages/' + encodeURIComponent(configId),
                { credentials: 'same-origin' }
            );
            if (!resp.ok) {
                showEntryOnly();
                loadPackageList();
                return;
            }
            const data = await resp.json();
            const manifest = data.manifest || {};
            showWorkspace(manifest, configId);
            setActiveTab(getTab());
        } catch (e) {
            console.error(e);
            showEntryOnly();
            loadPackageList();
        }
    }

    document.addEventListener('DOMContentLoaded', function () {
        ensureHubModalsOnBody();
        renderNewPackageEventChoices();
        bindTableSort();

        const configId = getConfigId();
        if (!configId) {
            showEntryOnly();
            loadPackageList();
        } else {
            initWorkspace(configId);
        }

        const newBtn = document.getElementById('race-config-new-btn');
        if (newBtn) newBtn.addEventListener('click', openNewModal);

        const cancelBtn = document.getElementById('race-config-new-cancel');
        if (cancelBtn) cancelBtn.addEventListener('click', closeNewModal);

        const modal = document.getElementById('race-config-new-modal');
        if (modal) {
            modal.addEventListener('click', function (e) {
                if (e.target === modal) closeNewModal();
            });
        }

        const createBtn = document.getElementById('race-config-create-btn');
        if (createBtn) createBtn.addEventListener('click', createPackage);

        attachResourceCodeInput(document.getElementById('org-settings-resource-code'));
        const orgResLabel = document.getElementById('org-settings-resource-label');
        if (orgResLabel) {
            orgResLabel.addEventListener('input', function () {
                showOrgFieldError('org-settings-resource-error', '');
            });
        }
        const orgResCode = document.getElementById('org-settings-resource-code');
        if (orgResCode) {
            orgResCode.addEventListener('input', function () {
                showOrgFieldError('org-settings-resource-error', '');
            });
        }
        const orgResAdd = document.getElementById('org-settings-resource-add');
        if (orgResAdd) orgResAdd.addEventListener('click', tryAddOrgSettingsResource);
        const eventLabelInput = document.getElementById('org-settings-event-label');
        const eventIdInput = document.getElementById('org-settings-event-id');
        if (eventLabelInput && eventIdInput) {
            eventLabelInput.addEventListener('input', function () {
                showOrgFieldError('org-settings-event-error', '');
                if (!orgSettingsEventIdTouched) {
                    eventIdInput.value = slugEventId(eventLabelInput.value);
                }
            });
            eventIdInput.addEventListener('input', function () {
                showOrgFieldError('org-settings-event-error', '');
                orgSettingsEventIdTouched = true;
                eventIdInput.value = slugEventId(eventIdInput.value);
                if (!eventIdInput.value) orgSettingsEventIdTouched = false;
            });
        }
        const orgEventAdd = document.getElementById('org-settings-event-add');
        if (orgEventAdd) orgEventAdd.addEventListener('click', tryAddOrgSettingsEvent);
        const orgSave = document.getElementById('org-settings-save');
        if (orgSave) orgSave.addEventListener('click', saveOrgSettingsPanel);
        const tzSelect = document.getElementById('org-settings-timezone');
        if (tzSelect) tzSelect.addEventListener('change', refreshOrgSettingsDirty);
        window.addEventListener('beforeunload', function (event) {
            if (!orgSettingsReady || orgSettingsSnapshot() === orgSettingsCleanSnapshot) return;
            event.preventDefault();
            event.returnValue = '';
        });

        const editCancel = document.getElementById('race-config-edit-cancel');
        if (editCancel) editCancel.addEventListener('click', closeEditPackageModal);
        const editSave = document.getElementById('race-config-edit-save');
        if (editSave) editSave.addEventListener('click', saveEditPackage);
        const editModal = document.getElementById('race-config-edit-package-modal');
        if (editModal) {
            editModal.addEventListener('click', function (e) {
                if (e.target === editModal) closeEditPackageModal();
            });
        }

        function switchWorkspaceTab(tab, cid) {
            window.history.pushState({}, '', buildConfigUrl(cid, tab));
            setActiveTab(tab);
            if (typeof window.rfRememberWorkspaceRoute === 'function') {
                window.rfRememberWorkspaceRoute();
            }
        }

        document.querySelectorAll('.race-config-hub-tab').forEach(function (btn) {
            btn.addEventListener('click', function () {
                const view = btn.getAttribute('data-hub-view');
                if (!view) return;
                window.history.pushState({}, '', buildConfigUrl(null, null, view));
                showHubView(view);
                if (typeof window.rfRememberWorkspaceRoute === 'function') {
                    window.rfRememberWorkspaceRoute();
                }
            });
        });

        document.addEventListener('race-config-show-legs-hub', function () {
            showHubView('legs');
        });

        document.querySelectorAll('#config-package-details-card .subnav-tab').forEach(function (btn) {
            btn.addEventListener('click', function (e) {
                const tab = btn.getAttribute('data-tab');
                const cid = getConfigId();
                if (!cid || !tab) return;
                if (tab === getTab()) return;
                e.preventDefault();
                if (getTab() === 'junctions' && !confirmLeaveDirtyJunctions()) return;
                if (getTab() === 'clearance' && !confirmLeaveDirtyClearance()) return;
                if (isPackageWorkspaceDirty() && window.configPackageCourse && window.configPackageCourse.saveAll) {
                    window.configPackageCourse
                        .saveAll()
                        .then(function () {
                            switchWorkspaceTab(tab, cid);
                        })
                        .catch(function (err) {
                            alert(
                                'Could not save changes before switching tabs: ' +
                                    (err.message || String(err))
                            );
                        });
                    return;
                }
                switchWorkspaceTab(tab, cid);
            });
        });

        window.addEventListener('popstate', function () {
            const cid = getConfigId();
            if (!cid) {
                showEntryOnly();
                return;
            }
            if (!document.getElementById('race-config-workspace')) return;
            setActiveTab(getTab());
        });
    });
})();
