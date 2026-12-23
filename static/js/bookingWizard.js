/**
 * bookingWizard.js
 * ----------------
 * 4-Step Frictionless Booking Wizard Controller
 * Manages state transitions, dynamic addon price calculations, time-slot selection,
 * and booking form submission.
 */

function dateKey(date) {
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${date.getFullYear()}-${month}-${day}`;
}

function slotHasStarted(date, slot, now) {
    const start = slot.split(' - ')[0];
    return date === dateKey(now) && new Date(`${date}T${start}`) <= now;
}

function bookingDateBounds(now, slots) {
    const today = dateKey(now);
    const min = new Date(now);
    const max = new Date(now);
    if (slots.every(slot => slotHasStarted(today, slot, now))) {
        min.setDate(min.getDate() + 1);
    }
    max.setDate(max.getDate() + 90);
    return { min: dateKey(min), max: dateKey(max) };
}

document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('booking-form');
    if (document.getElementById('panel-4').classList.contains('active')) return;

    // -------------------------------------------------------------------------
    // State Management for the multi-step booking wizard
    // -------------------------------------------------------------------------
    const state = {
        currentStep: 1,
        experienceId: null,
        experienceTitle: '',
        city: '',
        duration: 0,
        basePrice: 0.0,
        availableAddons: [],
        selectedAddons: [],
        visitDate: '',
        timeSlot: '',
        guestsCount: 1,
        totalPrice: 0.0
    };

    // DOM Elements
    const expSelect = document.getElementById('exp-select');
    const previewBox = document.getElementById('experience-preview-box');
    const previewTitle = document.getElementById('preview-title');
    const previewCity = document.getElementById('preview-city');
    const previewDesc = document.getElementById('preview-desc');
    const addonsContainer = document.getElementById('addons-container');
    const step1Price = document.getElementById('step1-price');
    const dateInput = document.getElementById('visit-date');
    const guestsSelect = document.getElementById('guests-count');
    const timeSlots = Array.from(document.querySelectorAll('.time-slot-pill'));
    const errorMsg = document.getElementById('booking-error-msg');

    function refreshSlots(now, useDefaultDate = false) {
        const bounds = bookingDateBounds(now, timeSlots.map(pill => pill.dataset.slot));
        dateInput.min = bounds.min;
        dateInput.max = bounds.max;
        if (useDefaultDate) dateInput.value = bounds.min;
        timeSlots.forEach(pill => {
            pill.disabled = slotHasStarted(dateInput.value, pill.dataset.slot, now);
        });
    }

    function selectSlot(selected) {
        timeSlots.forEach(pill => {
            pill.classList.toggle('active', pill === selected);
            pill.setAttribute('aria-pressed', String(pill === selected));
        });
        state.timeSlot = selected ? selected.dataset.slot : '';
    }

    refreshSlots(new Date(), !form.hasAttribute('data-retry'));
    selectSlot(timeSlots.find(pill => !pill.disabled && pill.classList.contains('active'))
        || timeSlots.find(pill => !pill.disabled));
    state.guestsCount = Number(guestsSelect.value);

    // -------------------------------------------------------------------------
    // Step Navigation Handlers
    // -------------------------------------------------------------------------
    function showStep(step) {
        state.currentStep = step;
        if (step === 2) {
            refreshSlots(new Date());
            selectSlot(timeSlots.find(pill => !pill.disabled && pill.dataset.slot === state.timeSlot)
                || timeSlots.find(pill => !pill.disabled));
        }
        
        // Update Panel Visibility
        for (let i = 1; i <= 4; i++) {
            const panel = document.getElementById(`panel-${i}`);
            const node = document.getElementById(`node-${i}`);
            if (panel) panel.classList.toggle('active', i === step);
            if (node) {
                node.classList.toggle('active', i === step);
                node.classList.toggle('completed', i < step);
                if (i === step) node.setAttribute('aria-current', 'step');
                else node.removeAttribute('aria-current');
            }
        }
        document.getElementById(`panel-${step}`).focus();
    }

    // Dynamic Price Calculation
    function calculateTotal() {
        const guests = parseInt(state.guestsCount, 10) || 1;
        const baseTotal = state.basePrice * guests;
        const addonsTotal = state.selectedAddons.reduce((sum, item) => sum + item.price, 0) * guests;
        state.totalPrice = baseTotal + addonsTotal;

        if (step1Price) {
            step1Price.textContent = `€${state.totalPrice.toFixed(2)}`;
        }
    }

    // Render Addons for Selected Experience
    function renderAddons(addons, selectedIds) {
        state.availableAddons = addons;
        state.selectedAddons = [];
        addonsContainer.innerHTML = '';

        if (!addons || addons.length === 0) {
            addonsContainer.innerHTML = '<p class="addon-empty-note">No optional add-ons available for this package.</p>';
            calculateTotal();
            return;
        }

        addons.forEach((addon, idx) => {
            const card = document.createElement('div');
            card.className = 'addon-choice-card';
            card.setAttribute('data-id', addon.id);
            card.innerHTML = `
                <div class="addon-choice-row">
                    <input type="checkbox" id="addon-${idx}" class="addon-checkbox">
                    <label for="addon-${idx}" class="addon-label"></label>
                </div>
                <span class="addon-price">+€${parseFloat(addon.price).toFixed(2)}</span>
            `;
            // Set as text, never interpolated into the markup above: an add-on
            // name is data, and data must never be able to become markup.
            card.querySelector('.addon-label').textContent = addon.name;

            const checkbox = card.querySelector('input[type="checkbox"]');
            checkbox.checked = selectedIds.includes(addon.id);
            if (checkbox.checked) {
                card.classList.add('selected');
                state.selectedAddons.push(addon);
            }
            
            card.addEventListener('click', (e) => {
                // A click on the <label> is already forwarded to the checkbox by
                // the browser, which fires a second click on the checkbox itself.
                // Toggling here as well would undo it, so let that one do the work.
                if (e.target.closest('label')) return;

                if (e.target !== checkbox) {
                    checkbox.checked = !checkbox.checked;
                }
                card.classList.toggle('selected', checkbox.checked);

                if (checkbox.checked) {
                    state.selectedAddons.push(addon);
                } else {
                    state.selectedAddons = state.selectedAddons.filter(a => a.id !== addon.id);
                }
                calculateTotal();
            });

            addonsContainer.appendChild(card);
        });

        calculateTotal();
    }

    // Handle Experience Selection Change
    function handleExperienceChange(selectedIds = []) {
        const selectedOption = expSelect.options[expSelect.selectedIndex];
        if (!selectedOption || !selectedOption.value) return;

        state.experienceId = selectedOption.value;
        state.basePrice = parseFloat(selectedOption.getAttribute('data-price')) || 0;
        state.city = selectedOption.getAttribute('data-city') || '';
        state.duration = selectedOption.getAttribute('data-duration') || '';
        
        let addons = [];
        try {
            addons = JSON.parse(selectedOption.getAttribute('data-addons') || '[]');
        } catch (e) {
            addons = [];
        }

        // Update preview
        previewBox.classList.remove('is-hidden');
        previewTitle.textContent = selectedOption.dataset.title;
        state.experienceTitle = previewTitle.textContent;
        previewCity.textContent = state.city;
        previewDesc.textContent = `Curated ${state.duration}-minute journey with priority access.`;

        renderAddons(addons, selectedIds);
    }

    if (expSelect) {
        expSelect.addEventListener('change', () => handleExperienceChange());
        // If pre-selected on page load
        if (expSelect.value) {
            handleExperienceChange(JSON.parse(form.dataset.selectedAddons));
        }
    }

    // Time Slot Selection
    timeSlots.forEach(pill => {
        pill.addEventListener('click', () => {
            selectSlot(pill);
            errorMsg.classList.remove('active');
        });
    });

    if (dateInput) {
        dateInput.addEventListener('change', () => {
            refreshSlots(new Date());
            selectSlot(timeSlots.find(pill => !pill.disabled));
            errorMsg.classList.remove('active');
        });
    }

    if (guestsSelect) {
        guestsSelect.addEventListener('change', () => {
            state.guestsCount = parseInt(guestsSelect.value, 10);
            calculateTotal();
        });
    }

    // -------------------------------------------------------------------------
    // Step Button Transitions
    // -------------------------------------------------------------------------
    const btnToStep2 = document.getElementById('btn-to-step2');
    const btnBackToStep1 = document.getElementById('btn-back-to-step1');
    const btnToStep3 = document.getElementById('btn-to-step3');
    const btnBackToStep2 = document.getElementById('btn-back-to-step2');
    const btnConfirm = document.getElementById('btn-confirm-booking');

    if (btnToStep2) {
        btnToStep2.addEventListener('click', () => {
            if (!state.experienceId) {
                alert('Please select a cultural experience package first.');
                return;
            }
            showStep(2);
        });
    }

    if (btnBackToStep1) {
        btnBackToStep1.addEventListener('click', () => showStep(1));
    }

    if (btnToStep3) {
        btnToStep3.addEventListener('click', () => {
            refreshSlots(new Date());
            const selected = timeSlots.find(pill => pill.dataset.slot === state.timeSlot);
            const invalidDate = !dateInput.value || !dateInput.validity.valid;
            if (invalidDate || !selected || selected.disabled) {
                if (selected?.disabled) selectSlot();
                errorMsg.textContent = invalidDate
                    ? `Choose a visit date between ${dateInput.min} and ${dateInput.max}.`
                    : 'Choose an available time slot.';
                errorMsg.classList.add('active');
                return;
            }
            errorMsg.classList.remove('active');
            state.visitDate = dateInput.value;
            calculateTotal();

            // Populate Step 3 Summary
            document.getElementById('summary-exp-title').textContent = state.experienceTitle;
            document.getElementById('summary-exp-city').textContent = state.city;
            document.getElementById('summary-date').textContent = state.visitDate;
            document.getElementById('summary-slot').textContent = state.timeSlot;
            document.getElementById('summary-guests').textContent = `${state.guestsCount} Guest(s)`;
            
            const addonNames = state.selectedAddons.map(a => a.name).join(', ');
            document.getElementById('summary-addons').textContent = addonNames || 'None (Standard Package)';
            document.getElementById('summary-total-price').textContent = `€${state.totalPrice.toFixed(2)}`;

            showStep(3);
        });
    }

    if (btnBackToStep2) {
        btnBackToStep2.addEventListener('click', () => showStep(2));
    }

    // -------------------------------------------------------------------------
    // Step 4: Submission to API
    // -------------------------------------------------------------------------
    if (btnConfirm) {
        btnConfirm.addEventListener('click', () => {
            // Client-side validation as a UX nicety
            if (!state.experienceId) {
                alert('Please select a cultural experience package first.');
                return;
            }
            if (!state.visitDate) {
                alert('Please pick a visit date.');
                return;
            }

            btnConfirm.disabled = true;
            btnConfirm.textContent = 'Securing Your Pass...';

            // Populate the form hidden fields
            const hiddenExpId = document.getElementById('hidden-experience-id');
            const hiddenDate = document.getElementById('hidden-visit-date');
            const hiddenSlot = document.getElementById('hidden-time-slot');
            const hiddenGuests = document.getElementById('hidden-guests-count');
            const hiddenAddons = document.getElementById('hidden-selected-addons-json');
            if (hiddenExpId) hiddenExpId.value = state.experienceId;
            if (hiddenDate) hiddenDate.value = state.visitDate;
            if (hiddenSlot) hiddenSlot.value = state.timeSlot;
            if (hiddenGuests) hiddenGuests.value = state.guestsCount;
            if (hiddenAddons) hiddenAddons.value = JSON.stringify(state.selectedAddons);

            form.submit();
        });
    }
});
