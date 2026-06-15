document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const addAccountForm = document.getElementById('add-account-form');
    const usernameInput = document.getElementById('username-input');
    const accountsList = document.getElementById('accounts-list');
    const accountCountBadge = document.getElementById('account-count');

    const postComposerForm = document.getElementById('post-composer-form');
    const tweetText = document.getElementById('tweet-text');
    const charProgress = document.getElementById('char-progress');
    const charNumber = document.getElementById('char-number');

    const imageInput = document.getElementById('image-input');
    const dropzone = document.getElementById('dropzone');
    const dropzoneDefault = document.getElementById('dropzone-default');
    const dropzonePreview = document.getElementById('dropzone-preview');
    const previewImg = document.getElementById('preview-img');
    const btnRemoveImage = document.getElementById('btn-remove-image');

    const selectAllAccounts = document.getElementById('select-all-accounts');
    const targetAccountsList = document.getElementById('target-accounts-list');

    const logsConsole = document.getElementById('logs-console');
    const btnClearLogs = document.getElementById('btn-clear-logs');
    const btnSubmitPost = document.getElementById('btn-submit-post');

    const toast = document.getElementById('toast');
    const toastMessage = document.getElementById('toast-message');

    const tabSingle = document.getElementById('tab-single');
    const tabLoop = document.getElementById('tab-loop');
    const panelSingle = document.getElementById('panel-single');
    const panelLoop = document.getElementById('panel-loop');

    const loopComposerForm = document.getElementById('loop-composer-form');
    const loopTweetsText = document.getElementById('loop-tweets-text');
    const loopCount = document.getElementById('loop-count');
    const loopDelay = document.getElementById('loop-delay');
    const selectAllAccountsLoop = document.getElementById('select-all-accounts-loop');
    const targetAccountsListLoop = document.getElementById('target-accounts-list-loop');
    const btnSubmitLoop = document.getElementById('btn-submit-loop');
    const replyToUrl = document.getElementById('reply-to-url');
    const loopReplyToUrl = document.getElementById('loop-reply-to-url');
    const loopUseRandomImage = document.getElementById('loop-use-random-image');

    const activeLoopStatus = document.getElementById('active-loop-status');
    const loopStatusProgress = document.getElementById('loop-status-progress');
    const loopStatusNextAction = document.getElementById('loop-status-next-action');
    const loopStatusCurrentText = document.getElementById('loop-status-current-text');
    const btnStopLoop = document.getElementById('btn-stop-loop');

    const tabEngage = document.getElementById('tab-engage');
    const panelEngage = document.getElementById('panel-engage');

    const engageComposerForm = document.getElementById('engage-composer-form');
    const engageQuery = document.getElementById('engage-query');
    const engageLimit = document.getElementById('engage-limit');
    const engageInterval = document.getElementById('engage-interval');
    const selectAllAccountsEngage = document.getElementById('select-all-accounts-engage');
    const targetAccountsListEngage = document.getElementById('target-accounts-list-engage');
    const btnSubmitEngage = document.getElementById('btn-submit-engage');

    const activeEngageStatus = document.getElementById('active-engage-status');
    const engageStatusInfo = document.getElementById('engage-status-info');
    const engageStatusNextAction = document.getElementById('engage-status-next-action');
    const btnStopEngage = document.getElementById('btn-stop-engage');
    const globalSynergySwitch = document.getElementById('global-synergy-switch');

    // State Variables
    let activeAccountsList = [];
    const ringCircumference = 2 * Math.PI * 14; // r = 14 -> ~87.96

    // Init SVG progress ring
    charProgress.style.strokeDasharray = `${ringCircumference} ${ringCircumference}`;
    charProgress.style.strokeDashoffset = ringCircumference;

    // Toast function
    function showToast(message, type = 'info') {
        toastMessage.textContent = message;
        toast.className = `toast toast-${type}`;

        // Trigger reflow
        void toast.offsetWidth;

        toast.classList.remove('hidden');

        setTimeout(() => {
            toast.classList.add('hidden');
        }, 4000);
    }

    // Dynamic Character Counter
    function updateCharCounter() {
        const length = tweetText.value.length;
        const remaining = 280 - length;
        charNumber.textContent = remaining;

        // Progress ring calculation
        const percent = Math.min((length / 280) * 100, 100);
        const offset = ringCircumference - (percent / 100) * ringCircumference;
        charProgress.style.strokeDashoffset = offset;

        // Color changes based on remaining characters
        if (remaining <= 20 && remaining > 5) {
            charProgress.style.stroke = 'var(--warning-color)';
            charNumber.style.color = 'var(--warning-color)';
        } else if (remaining <= 5) {
            charProgress.style.stroke = 'var(--error-color)';
            charNumber.style.color = 'var(--error-color)';
        } else {
            charProgress.style.stroke = 'var(--accent-color)';
            charNumber.style.color = 'var(--text-muted)';
        }
    }

    tweetText.addEventListener('input', updateCharCounter);

    // Fetch Accounts
    async function fetchAccounts() {
        try {
            const response = await fetch('/api/accounts');
            const accounts = await response.json();

            // Update account badge count
            accountCountBadge.textContent = `${accounts.length} Hesap`;

            if (accounts.length === 0) {
                accountsList.innerHTML = '<div class="list-placeholder">Henüz hesap eklenmemiş.</div>';
                targetAccountsList.innerHTML = '<div class="list-placeholder-small">Aktif hesap bulunamadı.</div>';
                activeAccountsList = [];
                return;
            }

            // Render accounts list
            accountsList.innerHTML = '';
            accounts.forEach(account => {
                const card = document.createElement('div');
                card.className = 'account-card';

                let statusLabel = 'Bekleniyor';
                let statusClass = 'pending';
                if (account.status === 'active') {
                    statusLabel = 'Aktif';
                    statusClass = 'active';
                } else if (account.status === 'error') {
                    statusLabel = 'Hata';
                    statusClass = 'error';
                }

                card.innerHTML = `
                    <div class="account-info">
                        <span class="account-name">${escapeHTML(account.display_name)}</span>
                        <span class="account-handle">@${escapeHTML(account.username)}</span>
                    </div>
                    <div class="account-actions">
                        <span class="status-badge ${statusClass}">${statusLabel}</span>
                        ${account.status !== 'pending' ? `
                            <button class="btn-icon verify" title="Bağlantıyı Doğrula" data-username="${account.username}">
                                <svg width="14" height="14" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M4 4v5h.582m15.356 2A8.001 8.001 0 1121.21 7.89M9 11l3 3L22 4"/></svg>
                            </button>
                        ` : ''}
                        <button class="btn-icon delete" title="Hesabı Sil" data-username="${account.username}">
                            <svg width="14" height="14" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/></svg>
                        </button>
                    </div>
                `;
                accountsList.appendChild(card);
            });

            // Bind actions to dynamically created buttons
            document.querySelectorAll('.btn-icon.verify').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    const username = btn.dataset.username;
                    verifyAccount(username);
                });
            });

            document.querySelectorAll('.btn-icon.delete').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    const username = btn.dataset.username;
                    if (confirm(`@${username} hesabını silmek istediğinize emin misiniz?`)) {
                        deleteAccount(username);
                    }
                });
            });

            // Update Target accounts checklist
            const active = accounts.filter(a => a.status === 'active');
            activeAccountsList = active.map(a => a.username);

            if (active.length === 0) {
                targetAccountsList.innerHTML = '<div class="list-placeholder-small">Aktif hesap bulunamadı.</div>';
                targetAccountsListLoop.innerHTML = '<div class="list-placeholder-small">Aktif hesap bulunamadı.</div>';
                targetAccountsListEngage.innerHTML = '<div class="list-placeholder-small">Aktif hesap bulunamadı.</div>';
                return;
            }

            // Keep selected map to preserve checkbox state during polling
            const checkedStates = {};
            document.querySelectorAll('.account-checkbox').forEach(cb => {
                checkedStates[cb.value] = cb.checked;
            });
            const checkedStatesLoop = {};
            document.querySelectorAll('.account-checkbox-loop').forEach(cb => {
                checkedStatesLoop[cb.value] = cb.checked;
            });
            const checkedStatesEngage = {};
            document.querySelectorAll('.account-checkbox-engage').forEach(cb => {
                checkedStatesEngage[cb.value] = cb.checked;
            });

            targetAccountsList.innerHTML = '';
            targetAccountsListLoop.innerHTML = '';
            targetAccountsListEngage.innerHTML = '';

            active.forEach(account => {
                const label = document.createElement('label');
                label.className = 'checkbox-container';
                const isChecked = checkedStates[account.username] !== undefined ? checkedStates[account.username] : true;
                label.innerHTML = `
                    <input type="checkbox" class="account-checkbox" value="${account.username}" ${isChecked ? 'checked' : ''}>
                    <span class="checkmark"></span>
                    @${escapeHTML(account.username)}
                `;
                targetAccountsList.appendChild(label);

                const labelLoop = document.createElement('label');
                labelLoop.className = 'checkbox-container';
                const isCheckedLoop = checkedStatesLoop[account.username] !== undefined ? checkedStatesLoop[account.username] : true;
                labelLoop.innerHTML = `
                    <input type="checkbox" class="account-checkbox-loop" value="${account.username}" ${isCheckedLoop ? 'checked' : ''}>
                    <span class="checkmark"></span>
                    @${escapeHTML(account.username)}
                `;
                targetAccountsListLoop.appendChild(labelLoop);

                const labelEngage = document.createElement('label');
                labelEngage.className = 'checkbox-container';
                const isCheckedEngage = checkedStatesEngage[account.username] !== undefined ? checkedStatesEngage[account.username] : true;
                labelEngage.innerHTML = `
                    <input type="checkbox" class="account-checkbox-engage" value="${account.username}" ${isCheckedEngage ? 'checked' : ''}>
                    <span class="checkmark"></span>
                    @${escapeHTML(account.username)}
                `;
                targetAccountsListEngage.appendChild(labelEngage);
            });

            // Check if all are checked to align the "Select All" state
            updateSelectAllState();
            updateSelectAllStateLoop();
            updateSelectAllStateEngage();

            // Bind checkbox events
            document.querySelectorAll('.account-checkbox').forEach(cb => {
                cb.addEventListener('change', updateSelectAllState);
            });
            document.querySelectorAll('.account-checkbox-loop').forEach(cb => {
                cb.addEventListener('change', updateSelectAllStateLoop);
            });
            document.querySelectorAll('.account-checkbox-engage').forEach(cb => {
                cb.addEventListener('change', updateSelectAllStateEngage);
            });

        } catch (error) {
            console.error('Error fetching accounts:', error);
        }
    }

    function updateSelectAllState() {
        const checkboxes = document.querySelectorAll('.account-checkbox');
        if (checkboxes.length === 0) return;

        const allChecked = Array.from(checkboxes).every(cb => cb.checked);
        selectAllAccounts.checked = allChecked;
    }

    function updateSelectAllStateLoop() {
        const checkboxes = document.querySelectorAll('.account-checkbox-loop');
        if (checkboxes.length === 0) return;

        const allChecked = Array.from(checkboxes).every(cb => cb.checked);
        selectAllAccountsLoop.checked = allChecked;
    }

    function updateSelectAllStateEngage() {
        const checkboxes = document.querySelectorAll('.account-checkbox-engage');
        if (checkboxes.length === 0) return;

        const allChecked = Array.from(checkboxes).every(cb => cb.checked);
        selectAllAccountsEngage.checked = allChecked;
    }

    // Toggle Select All Accounts
    selectAllAccounts.addEventListener('change', () => {
        const checked = selectAllAccounts.checked;
        document.querySelectorAll('.account-checkbox').forEach(cb => {
            cb.checked = checked;
        });
    });

    selectAllAccountsLoop.addEventListener('change', () => {
        const checked = selectAllAccountsLoop.checked;
        document.querySelectorAll('.account-checkbox-loop').forEach(cb => {
            cb.checked = checked;
        });
    });

    selectAllAccountsEngage.addEventListener('change', () => {
        const checked = selectAllAccountsEngage.checked;
        document.querySelectorAll('.account-checkbox-engage').forEach(cb => {
            cb.checked = checked;
        });
    });

    // Add Account Submit
    addAccountForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const username = usernameInput.value.trim().replace('@', '');
        if (!username) return;

        try {
            const response = await fetch('/api/accounts/add', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username })
            });
            const data = await response.json();

            if (data.success) {
                showToast(data.message, 'info');
                usernameInput.value = '';
                fetchAccounts();
            } else {
                showToast(data.message, 'error');
            }
        } catch (error) {
            showToast('Hesap eklenirken hata oluştu.', 'error');
        }
    });

    // Delete Account
    async function deleteAccount(username) {
        try {
            const response = await fetch(`/api/accounts/${username}`, {
                method: 'DELETE'
            });
            const data = await response.json();
            if (data.success) {
                showToast(data.message, 'success');
                fetchAccounts();
            } else {
                showToast(data.message, 'error');
            }
        } catch (error) {
            showToast('Hesap silinirken hata oluştu.', 'error');
        }
    }

    // Verify Account
    async function verifyAccount(username) {
        try {
            showToast(`@${username} oturumu doğrulanıyor...`, 'info');
            const response = await fetch(`/api/accounts/${username}/verify`, {
                method: 'POST'
            });
            const data = await response.json();
            if (data.success) {
                fetchAccounts();
            } else {
                showToast(data.message, 'error');
            }
        } catch (error) {
            showToast('Doğrulama başlatılamadı.', 'error');
        }
    }

    // Fetch Logs
    async function fetchLogs() {
        try {
            const response = await fetch('/api/logs');
            const logs = await response.json();

            if (logs.length === 0) {
                return;
            }

            // Get standard scrolling behavior (if user is at bottom, auto scroll)
            const shouldScroll = logsConsole.scrollHeight - logsConsole.clientHeight <= logsConsole.scrollTop + 20;

            logsConsole.innerHTML = '';
            logs.forEach(log => {
                const row = document.createElement('div');

                let statusClass = 'info';
                let statusText = 'Paylaşılıyor';
                if (log.status === 'success') {
                    statusClass = 'success';
                    statusText = 'Başarılı';
                } else if (log.status === 'failed') {
                    statusClass = 'failed';
                    statusText = `Hata (${log.error_message || 'Bilinmeyen Hata'})`;
                }

                row.className = `log-row ${statusClass}`;

                const timeStr = formatIsoTime(log.sent_at);
                const hasImage = log.image_path ? ' 🖼️' : '';
                const isReply = log.reply_to_url ? ` 💬 <a href="${escapeHTML(log.reply_to_url)}" target="_blank" class="log-reply-link" title="Yanıta Git">Yanıt</a>` : '';

                row.innerHTML = `
                    <span class="log-time">[${timeStr}]</span>
                    <span class="log-message">
                        <strong>@${escapeHTML(log.username)}</strong>: 
                        "${escapeHTML(truncateString(log.content, 40))}" ${hasImage}${isReply} 
                        &rarr; <strong>${statusText}</strong>
                    </span>
                `;
                logsConsole.appendChild(row);
            });

            if (shouldScroll) {
                logsConsole.scrollTop = logsConsole.scrollHeight;
            }
        } catch (error) {
            console.error('Error fetching logs:', error);
        }
    }

    // Clear Logs (Server-side and local UI)
    btnClearLogs.addEventListener('click', async () => {
        try {
            const response = await fetch('/api/logs', {
                method: 'DELETE'
            });
            const data = await response.json();
            if (data.success) {
                logsConsole.innerHTML = `
                    <div class="log-row info">
                        <span class="log-time">[Sistem]</span>
                        <span class="log-message">Günlük temizlendi. Yeni işlemler listelenecektir.</span>
                    </div>
                `;
                showToast(data.message, 'success');
            } else {
                showToast('Loglar temizlenirken hata oluştu.', 'error');
            }
        } catch (error) {
            showToast('Loglar temizlenirken hata oluştu.', 'error');
        }
    });

    // Image Input & Drag Drop
    dropzone.addEventListener('click', () => {
        imageInput.click();
    });

    // Handle drag events
    ['dragenter', 'dragover'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            dropzone.classList.add('hover');
        }, false);
    });

    ['dragleave', 'drop'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            dropzone.classList.remove('hover');
        }, false);
    });

    dropzone.addEventListener('drop', (e) => {
        const dt = e.dataTransfer;
        const files = dt.files;
        if (files.length > 0) {
            handleImageFile(files[0]);
        }
    });

    imageInput.addEventListener('change', (e) => {
        if (imageInput.files.length > 0) {
            handleImageFile(imageInput.files[0]);
        }
    });

    function handleImageFile(file) {
        if (!file.type.startsWith('image/')) {
            showToast('Lütfen sadece görsel yükleyin.', 'error');
            return;
        }

        if (file.size > 5 * 1024 * 1024) {
            showToast('Görsel boyutu maksimum 5MB olmalıdır.', 'error');
            return;
        }

        const reader = new FileReader();
        reader.readAsDataURL(file);
        reader.onloadend = () => {
            previewImg.src = reader.result;
            dropzoneDefault.classList.add('hidden');
            dropzonePreview.classList.remove('hidden');
        };
    }

    btnRemoveImage.addEventListener('click', (e) => {
        e.stopPropagation(); // Avoid triggering file select dialog
        imageInput.value = '';
        previewImg.src = '';
        dropzonePreview.classList.add('hidden');
        dropzoneDefault.classList.remove('hidden');
    });

    // Post Composer Submit
    postComposerForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const text = tweetText.value.trim();
        if (!text) {
            showToast('Lütfen paylaşmak istediğiniz metni yazın.', 'error');
            return;
        }

        // Get selected accounts
        const selectedCheckboxes = document.querySelectorAll('.account-checkbox:checked');
        if (selectedCheckboxes.length === 0) {
            showToast('Lütfen en az bir paylaşım yapılacak aktif hesap seçin.', 'error');
            return;
        }

        const selectedAccounts = Array.from(selectedCheckboxes).map(cb => cb.value);

        // Prepare Form Data
        const formData = new FormData();
        formData.append('text', text);
        formData.append('accounts', selectedAccounts.join(','));
        if (replyToUrl.value.trim()) {
            formData.append('reply_to_url', replyToUrl.value.trim());
        }

        if (imageInput.files.length > 0) {
            formData.append('image', imageInput.files[0]);
        }

        // UI Loading State
        btnSubmitPost.disabled = true;
        btnSubmitPost.querySelector('span').textContent = 'Sıraya Alınıyor...';

        try {
            const response = await fetch('/api/post', {
                method: 'POST',
                body: formData
            });

            const data = await response.json();

            if (response.ok && data.success) {
                showToast(data.message, 'success');
                // Clear form
                tweetText.value = '';
                replyToUrl.value = '';
                updateCharCounter();

                // Clear media
                imageInput.value = '';
                previewImg.src = '';
                dropzonePreview.classList.add('hidden');
                dropzoneDefault.classList.remove('hidden');

                // Quick refresh
                fetchLogs();
            } else {
                showToast(data.detail || data.message || 'Gönderi sıraya alınamadı.', 'error');
            }
        } catch (error) {
            showToast('Sunucu ile iletişim kurulurken hata oluştu.', 'error');
        } finally {
            btnSubmitPost.disabled = false;
            btnSubmitPost.querySelector('span').textContent = 'Gönderiyi Sıraya Al';
        }
    });

    // Utility Helpers
    function escapeHTML(str) {
        if (!str) return '';
        return str.replace(/[&<>'"]/g,
            tag => ({
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                "'": '&#39;',
                '"': '&quot;'
            }[tag] || tag)
        );
    }

    function truncateString(str, num) {
        if (!str) return '';
        if (str.length <= num) return str;
        return str.slice(0, num) + '...';
    }

    function formatIsoTime(isoString) {
        try {
            const date = new Date(isoString);
            const hrs = String(date.getHours()).padStart(2, '0');
            const mins = String(date.getMinutes()).padStart(2, '0');
            const secs = String(date.getSeconds()).padStart(2, '0');
            return `${hrs}:${mins}:${secs}`;
        } catch (e) {
            return '--:--:--';
        }
    }

    // Tab Switching Logic
    tabSingle.addEventListener('click', () => {
        tabSingle.classList.add('active');
        tabLoop.classList.remove('active');
        tabEngage.classList.remove('active');
        panelSingle.classList.remove('hidden');
        panelLoop.classList.add('hidden');
        panelEngage.classList.add('hidden');
    });

    tabLoop.addEventListener('click', () => {
        tabLoop.classList.add('active');
        tabSingle.classList.remove('active');
        tabEngage.classList.remove('active');
        panelLoop.classList.remove('hidden');
        panelSingle.classList.add('hidden');
        panelEngage.classList.add('hidden');
        checkLoopStatus();
    });

    tabEngage.addEventListener('click', () => {
        tabEngage.classList.add('active');
        tabSingle.classList.remove('active');
        tabLoop.classList.remove('active');
        panelEngage.classList.remove('hidden');
        panelSingle.classList.add('hidden');
        panelLoop.classList.add('hidden');
        checkEngageStatus();
    });

    // Loop Posting Submit
    loopComposerForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const rawTexts = loopTweetsText.value.split('\n');
        const texts = rawTexts.map(t => t.trim()).filter(t => t.length > 0);

        if (texts.length === 0) {
            showToast('Lütfen en az bir metin girin.', 'error');
            return;
        }

        const count = parseInt(loopCount.value, 10);
        const delay = parseInt(loopDelay.value, 10);

        if (isNaN(count) || count < 1) {
            showToast('Geçersiz döngü sayısı.', 'error');
            return;
        }

        if (isNaN(delay) || delay < 1) {
            showToast('Bekleme süresi en az 1 saniye olmalıdır.', 'error');
            return;
        }

        const selectedCheckboxes = document.querySelectorAll('.account-checkbox-loop:checked');
        if (selectedCheckboxes.length === 0) {
            showToast('Lütfen en az bir aktif hesap seçin.', 'error');
            return;
        }

        const selectedAccounts = Array.from(selectedCheckboxes).map(cb => cb.value);

        btnSubmitLoop.disabled = true;
        btnSubmitLoop.querySelector('span').textContent = 'Başlatılıyor...';

        try {
            const reqBody = {
                texts: texts,
                loop_count: count,
                delay: delay,
                accounts: selectedAccounts.join(','),
                use_random_image: loopUseRandomImage.checked
            };
            if (loopReplyToUrl.value.trim()) {
                reqBody.reply_to_url = loopReplyToUrl.value.trim();
            }

            const response = await fetch('/api/post/loop', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(reqBody)
            });

            const data = await response.json();

            if (response.ok && data.success) {
                showToast(data.message, 'success');
                loopTweetsText.value = '';
                loopReplyToUrl.value = '';
                checkLoopStatus();
            } else {
                showToast(data.detail || data.message || 'Döngü başlatılamadı.', 'error');
            }
        } catch (error) {
            showToast('Sunucu ile iletişim kurulurken hata oluştu.', 'error');
        } finally {
            btnSubmitLoop.disabled = false;
            btnSubmitLoop.querySelector('span').textContent = 'Döngülü Paylaşımı Başlat';
        }
    });

    // Check Active Loop Status
    async function checkLoopStatus() {
        try {
            const response = await fetch('/api/post/loop/status');
            const data = await response.json();

            if (data.active) {
                activeLoopStatus.classList.remove('hidden');
                btnSubmitLoop.disabled = true;
                btnSubmitLoop.querySelector('span').textContent = 'Aktif Döngü Çalışıyor';

                const s = data.status;
                loopStatusProgress.innerHTML = `Döngü: <strong>${s.current_loop}/${s.total_loops}</strong> | Metin: <strong>${s.current_text_index}/${s.total_texts}</strong>`;

                if (s.status === 'sleeping') {
                    loopStatusNextAction.textContent = `Bekleniyor (${s.remaining_sleep}s kaldı)`;
                } else {
                    loopStatusNextAction.textContent = 'Paylaşım Yapılıyor...';
                }

                loopStatusCurrentText.textContent = truncateString(s.current_text, 80);
            } else {
                activeLoopStatus.classList.add('hidden');
                btnSubmitLoop.disabled = false;
                btnSubmitLoop.querySelector('span').textContent = 'Döngülü Paylaşımı Başlat';
            }
        } catch (error) {
            console.error('Error checking loop status:', error);
        }
    }

    // Stop Active Loop
    btnStopLoop.addEventListener('click', async () => {
        if (!confirm('Aktif döngülü paylaşımı durdurmak istediğinize emin misiniz?')) return;

        btnStopLoop.disabled = true;
        btnStopLoop.textContent = 'Durduruluyor...';

        try {
            const response = await fetch('/api/post/loop/cancel', {
                method: 'POST'
            });
            const data = await response.json();

            if (data.success) {
                showToast(data.message, 'info');
                checkLoopStatus();
            } else {
                showToast('Döngü durdurulurken hata oluştu.', 'error');
            }
        } catch (error) {
            showToast('Döngü durdurulurken hata oluştu.', 'error');
        } finally {
            btnStopLoop.disabled = false;
            btnStopLoop.textContent = 'Döngüyü Durdur';
        }
    });

    // Engage Posting Submit
    engageComposerForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const query = engageQuery.value.trim();
        if (!query) {
            showToast('Lütfen arama kelimesi veya link girin.', 'error');
            return;
        }

        const limit = parseInt(engageLimit.value, 10);
        const interval = parseInt(engageInterval.value, 10);

        if (isNaN(limit) || limit < 1) {
            showToast('Geçersiz limit.', 'error');
            return;
        }

        if (isNaN(interval) || interval < 1) {
            showToast('Kontrol sıklığı en az 1 dakika olmalıdır.', 'error');
            return;
        }

        const selectedCheckboxes = document.querySelectorAll('.account-checkbox-engage:checked');
        if (selectedCheckboxes.length === 0) {
            showToast('Lütfen en az bir aktif hesap seçin.', 'error');
            return;
        }

        const selectedAccounts = Array.from(selectedCheckboxes).map(cb => cb.value);

        btnSubmitEngage.disabled = true;
        btnSubmitEngage.querySelector('span').textContent = 'Başlatılıyor...';

        try {
            const reqBody = {
                query_or_url: query,
                limit: limit,
                interval_mins: interval,
                accounts: selectedAccounts.join(',')
            };

            const response = await fetch('/api/engage/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(reqBody)
            });

            const data = await response.json();

            if (response.ok && data.success) {
                showToast(data.message, 'success');
                engageQuery.value = '';
                checkEngageStatus();
            } else {
                showToast(data.detail || data.message || 'Görev başlatılamadı.', 'error');
            }
        } catch (error) {
            showToast('Sunucu ile iletişim kurulurken hata oluştu.', 'error');
        } finally {
            btnSubmitEngage.disabled = false;
            btnSubmitEngage.querySelector('span').textContent = 'Oto Beğeni & RT Görevini Başlat';
        }
    });

    // Check Active Engage Status
    async function checkEngageStatus() {
        try {
            const response = await fetch('/api/engage/status');
            const data = await response.json();

            if (data.active) {
                activeEngageStatus.classList.remove('hidden');
                btnSubmitEngage.disabled = true;
                btnSubmitEngage.querySelector('span').textContent = 'Aktif Görev Çalışıyor';

                const s = data.status;
                engageStatusInfo.innerHTML = `Arama: <strong>${escapeHTML(s.query_or_url)}</strong> | Limit: <strong>${s.limit}</strong> | Sıklık: <strong>${s.interval_mins} dk</strong>`;

                if (s.status === 'sleeping') {
                    const mins = Math.floor(s.remaining_sleep / 60);
                    const secs = s.remaining_sleep % 60;
                    engageStatusNextAction.textContent = `Bekleniyor (${mins}dk ${secs}s kaldı)`;
                } else {
                    engageStatusNextAction.textContent = 'Etkileşim İşlemleri Yapılıyor...';
                }
            } else {
                activeEngageStatus.classList.add('hidden');
                btnSubmitEngage.disabled = false;
                btnSubmitEngage.querySelector('span').textContent = 'Oto Beğeni & RT Görevini Başlat';
            }
        } catch (error) {
            console.error('Error checking engage status:', error);
        }
    }

    // Stop Active Engage
    btnStopEngage.addEventListener('click', async () => {
        if (!confirm('Aktif beğeni & RT görevini durdurmak istediğinize emin misiniz?')) return;

        btnStopEngage.disabled = true;
        btnStopEngage.textContent = 'Durduruluyor...';

        try {
            const response = await fetch('/api/engage/cancel', {
                method: 'POST'
            });
            const data = await response.json();

            if (data.success) {
                showToast(data.message, 'info');
                checkEngageStatus();
            } else {
                showToast('Görev durdurulurken hata oluştu.', 'error');
            }
        } catch (error) {
            showToast('Görev durdurulurken hata oluştu.', 'error');
        } finally {
            btnStopEngage.disabled = false;
            btnStopEngage.textContent = 'Görevi Durdur';
        }
    });

    // Fetch Synergy Settings
    async function fetchSynergySettings() {
        try {
            const response = await fetch('/api/settings/synergy');
            const data = await response.json();
            globalSynergySwitch.checked = data.enabled;
        } catch (error) {
            console.error('Error fetching synergy settings:', error);
        }
    }

    // Toggle Synergy Setting
    globalSynergySwitch.addEventListener('change', async () => {
        const enabled = globalSynergySwitch.checked;
        try {
            const response = await fetch('/api/settings/synergy', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ enabled })
            });
            const data = await response.json();
            if (response.ok && data.success) {
                showToast(data.message, 'success');
            } else {
                showToast(data.message || 'Sinerji modu değiştirilemedi.', 'error');
                globalSynergySwitch.checked = !enabled;
            }
        } catch (error) {
            showToast('Sunucu ile iletişim kurulurken hata oluştu.', 'error');
            globalSynergySwitch.checked = !enabled;
        }
    });

    fetchSynergySettings();

    // Concurrency Settings Logic
    const systemSettingsForm = document.getElementById('system-settings-form');
    const settingsPostingLimit = document.getElementById('settings-posting-limit');
    const settingsEngageLimit = document.getElementById('settings-engage-limit');
    const settingsStaggerDelay = document.getElementById('settings-stagger-delay');
    const settingsSynergyLimit = document.getElementById('settings-synergy-limit');
    const settingsSynergyDelay = document.getElementById('settings-synergy-delay');
    const btnSaveSettings = document.getElementById('btn-save-settings');

    async function fetchConcurrencySettings() {
        try {
            const response = await fetch('/api/settings/concurrency');
            const data = await response.json();
            if (response.ok) {
                settingsPostingLimit.value = data.posting_limit;
                settingsEngageLimit.value = data.engage_limit;
                settingsStaggerDelay.value = data.staggered_delay_ms;
                if (settingsSynergyLimit) settingsSynergyLimit.value = data.synergy_limit || 2;
                if (settingsSynergyDelay) settingsSynergyDelay.value = data.synergy_delay_ms || 15000;
            }
        } catch (error) {
            console.error('Error fetching concurrency settings:', error);
        }
    }

    if (systemSettingsForm) {
        systemSettingsForm.addEventListener('submit', async (e) => {
            e.preventDefault();

            const postingLimit = parseInt(settingsPostingLimit.value) || 5;
            const engageLimit = parseInt(settingsEngageLimit.value) || 3;
            const staggerDelay = isNaN(parseInt(settingsStaggerDelay.value)) ? 2000 : parseInt(settingsStaggerDelay.value);
            const synergyLimit = (settingsSynergyLimit && !isNaN(parseInt(settingsSynergyLimit.value))) ? parseInt(settingsSynergyLimit.value) : 2;
            const synergyDelay = (settingsSynergyDelay && !isNaN(parseInt(settingsSynergyDelay.value))) ? parseInt(settingsSynergyDelay.value) : 15000;

            btnSaveSettings.disabled = true;
            btnSaveSettings.querySelector('span').textContent = 'Kaydediliyor...';

            try {
                const response = await fetch('/api/settings/concurrency', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        posting_limit: postingLimit,
                        engage_limit: engageLimit,
                        staggered_delay_ms: staggerDelay,
                        synergy_limit: synergyLimit,
                        synergy_delay_ms: synergyDelay
                    })
                });
                const data = await response.json();
                if (response.ok && data.success) {
                    showToast(data.message, 'success');
                } else {
                    let errMsg = 'Ayarlar kaydedilemedi.';
                    if (data.detail) {
                        if (Array.isArray(data.detail)) {
                            errMsg = data.detail.map(err => {
                                const field = err.loc ? err.loc[err.loc.length - 1] : 'alan';
                                return `${field}: ${err.msg}`;
                            }).join(', ');
                        } else {
                            errMsg = data.detail;
                        }
                    } else if (data.message) {
                        errMsg = data.message;
                    }
                    showToast(errMsg, 'error');
                }
            } catch (error) {
                showToast('Sunucu ile iletişim kurulurken hata oluştu.', 'error');
            } finally {
                btnSaveSettings.disabled = false;
                btnSaveSettings.querySelector('span').textContent = 'Ayarları Kaydet';
            }
        });
    }

    fetchConcurrencySettings();


    async function fetchLoopConfig() {
        try {
            const response = await fetch('/api/settings/loop_config');
            const data = await response.json();
            if (response.ok) {
                if (data.texts) document.getElementById('loop-tweets-text').value = data.texts;
                if (data.loop_count) document.getElementById('loop-count').value = data.loop_count;
                if (data.delay) document.getElementById('loop-delay').value = data.delay;
                if (data.reply_to_url) document.getElementById('loop-reply-to-url').value = data.reply_to_url;
                if (data.use_random_image !== undefined) {
                    document.getElementById('loop-use-random-image').checked = data.use_random_image;
                }
            }
        } catch (error) {
            console.error('Error fetching loop config:', error);
        }
    }
    fetchLoopConfig();

    async function fetchSystemStats() {
        try {
            const response = await fetch(`/api/status/stats?t=${Date.now()}`, { cache: 'no-store' });
            const data = await response.json();
            if (response.ok) {
                const countElem = document.getElementById('active-browsers-count');
                if (countElem) {
                    countElem.textContent = data.active_browsers;
                }
                const postsCountElem = document.getElementById('successful-posts-count');
                if (postsCountElem) {
                    postsCountElem.textContent = data.successful_posts;
                }
            }
        } catch (error) {
            console.error('Error fetching system stats:', error);
        }
    }

    // Polling System
    fetchAccounts();
    fetchLogs();
    checkLoopStatus();
    checkEngageStatus();
    fetchSystemStats();

    setInterval(() => {
        fetchAccounts();
        fetchLogs();
        checkLoopStatus();
        checkEngageStatus();
        fetchSystemStats();
    }, 3000);
});
