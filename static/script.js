/**
 * Sales Forecasting Dashboard - Interactive Frontend Logic
 * Integrated with Chart.js CDN and Flask API
 */

document.addEventListener('DOMContentLoaded', () => {
    initQuarterCalculator();
    initMobileNav();
    initPredictionForm();
    initQuickFillButton();
    initCharts();
    initSmoothScroll();
});

// Format numbers as currency with commas
function formatCurrency(amount) {
    if (isNaN(amount)) return '$0.00';
    return '$' + Number(amount).toLocaleString('en-US', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

// Auto-calculate Quarter when Month input changes
function initQuarterCalculator() {
    const monthInput = document.getElementById('month');
    const quarterInput = document.getElementById('quarter');

    if (monthInput && quarterInput) {
        const updateQuarter = () => {
            const month = parseInt(monthInput.value, 10);
            if (month >= 1 && month <= 12) {
                const quarter = Math.ceil(month / 3);
                quarterInput.value = quarter;
            } else {
                quarterInput.value = '';
            }
        };

        monthInput.addEventListener('input', updateQuarter);
        monthInput.addEventListener('change', updateQuarter);
        updateQuarter();
    }
}

// Mobile Sidebar Toggle
function initMobileNav() {
    const toggleBtn = document.getElementById('mobileToggle');
    const sidebar = document.querySelector('.sidebar');

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener('click', () => {
            sidebar.classList.toggle('open');
        });

        // Close sidebar when clicking on a nav link on mobile
        document.querySelectorAll('.sidebar-nav .nav-link').forEach(link => {
            link.addEventListener('click', () => {
                if (window.innerWidth <= 900) {
                    sidebar.classList.remove('open');
                }
            });
        });
    }
}

// Quick Fill with latest dataset values
function initQuickFillButton() {
    const quickFillBtn = document.getElementById('btnQuickFill');
    if (!quickFillBtn || !window.DASHBOARD_DATA) return;

    quickFillBtn.addEventListener('click', () => {
        const latest = window.DASHBOARD_DATA.latest_data;
        if (!latest) return;

        const nextYear = latest.next_year || new Date().getFullYear();
        const nextMonth = latest.next_month || 1;

        if (document.getElementById('year')) document.getElementById('year').value = nextYear;
        if (document.getElementById('month')) {
            document.getElementById('month').value = nextMonth;
            document.getElementById('month').dispatchEvent(new Event('input'));
        }
        if (document.getElementById('lag_1')) document.getElementById('lag_1').value = latest.lag_1 || 0;
        if (document.getElementById('lag_2')) document.getElementById('lag_2').value = latest.lag_2 || 0;
        if (document.getElementById('lag_3')) document.getElementById('lag_3').value = latest.lag_3 || 0;

        showToast('Form populated with latest historical lags!', 'info');
    });
}

// Prediction Form AJAX Handler
function initPredictionForm() {
    const form = document.getElementById('predictionForm');
    const resultBox = document.getElementById('predictionResult');
    const predictedValueEl = document.getElementById('predictedValueText');
    const predictBtn = document.getElementById('predictSubmitBtn');
    const alertContainer = document.getElementById('formAlertContainer');

    if (!form) return;

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        // Clear previous error
        if (alertContainer) alertContainer.innerHTML = '';

        const year = document.getElementById('year').value;
        const month = document.getElementById('month').value;
        const quarter = document.getElementById('quarter').value;
        const lag_1 = document.getElementById('lag_1').value;
        const lag_2 = document.getElementById('lag_2').value;
        const lag_3 = document.getElementById('lag_3').value;

        // Basic validation
        if (!year || !month || !lag_1 || !lag_2 || !lag_3) {
            showFormError('Please fill in all required fields.');
            return;
        }

        // Set Loading state
        const originalBtnText = predictBtn.innerHTML;
        predictBtn.disabled = true;
        predictBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Predicting...';

        try {
            const response = await fetch('/predict', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Accept': 'application/json'
                },
                body: JSON.stringify({
                    year: parseFloat(year),
                    month: parseFloat(month),
                    quarter: parseFloat(quarter),
                    lag_1: parseFloat(lag_1),
                    lag_2: parseFloat(lag_2),
                    lag_3: parseFloat(lag_3)
                })
            });

            const data = await response.json();

            if (response.ok && data.success) {
                if (predictedValueEl) {
                    predictedValueEl.textContent = formatCurrency(data.prediction);
                }
                if (resultBox) {
                    resultBox.style.display = 'flex';
                    resultBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                }

                // Update metadata if available
                const metaEl = document.getElementById('predictionMetaPeriod');
                if (metaEl) {
                    metaEl.textContent = `Period: ${data.input_data.Month}/${data.input_data.Year} (Q${data.input_data.Quarter})`;
                }
            } else {
                showFormError(data.error || 'Prediction failed. Please check your inputs.');
            }
        } catch (err) {
            console.error('Prediction request error:', err);
            showFormError('Network or server error while predicting sales.');
        } finally {
            predictBtn.disabled = false;
            predictBtn.innerHTML = originalBtnText;
        }
    });

    function showFormError(msg) {
        if (alertContainer) {
            alertContainer.innerHTML = `
                <div class="alert alert-danger">
                    <i class="fas fa-exclamation-circle"></i>
                    <span>${msg}</span>
                </div>
            `;
        }
    }
}

// Chart.js Theme Defaults
Chart.defaults.color = '#94a3b8';
Chart.defaults.font.family = "'Plus Jakarta Sans', -apple-system, sans-serif";
Chart.defaults.plugins.legend.labels.usePointStyle = true;
Chart.defaults.plugins.legend.labels.pointStyle = 'circle';

function initCharts() {
    if (!window.DASHBOARD_DATA) return;
    const data = window.DASHBOARD_DATA;

    // 1. Monthly Sales Trend Chart
    renderMonthlySalesChart(data.monthly_trend);

    // 2. 6-Month Forecast Dual Chart
    renderForecastChart(data.historical_recent, data.forecast_data);

    // 3. Yearly Sales Comparison
    renderYearlySalesChart(data.yearly_sales);

    // 4. Quarterly Sales Breakdown
    renderQuarterlySalesChart(data.quarterly_sales);

    // 5. Category Sales Breakdown (if available)
    if (data.category_sales && data.category_sales.labels && data.category_sales.labels.length > 0) {
        renderCategorySalesChart(data.category_sales);
    } else {
        const catCard = document.getElementById('categoryCardWrapper');
        if (catCard) catCard.style.display = 'none';
    }

    // 6. Feature Importance Bar Chart
    if (data.feature_importance && data.feature_importance.features) {
        renderFeatureImportanceChart(data.feature_importance);
    }
}

// Monthly Trend Line Chart
function renderMonthlySalesChart(trendData) {
    const ctx = document.getElementById('monthlySalesChart');
    if (!ctx || !trendData) return;

    new Chart(ctx, {
        type: 'line',
        data: {
            labels: trendData.dates || [],
            datasets: [{
                label: 'Monthly Sales ($)',
                data: trendData.sales || [],
                borderColor: '#10b981',
                backgroundColor: 'rgba(16, 185, 129, 0.08)',
                borderWidth: 2.5,
                fill: true,
                tension: 0.35,
                pointBackgroundColor: '#10b981',
                pointBorderColor: '#ffffff',
                pointBorderWidth: 1.5,
                pointRadius: 3.5,
                pointHoverRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { intersect: false, mode: 'index' },
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#131b2e',
                    titleColor: '#f8fafc',
                    bodyColor: '#10b981',
                    borderColor: 'rgba(255,255,255,0.1)',
                    borderWidth: 1,
                    padding: 12,
                    callbacks: {
                        label: (context) => ` Sales: ${formatCurrency(context.parsed.y)}`
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(255, 255, 255, 0.04)' },
                    ticks: { maxRotation: 45, maxTicksLimit: 14 }
                },
                y: {
                    grid: { color: 'rgba(255, 255, 255, 0.04)' },
                    ticks: {
                        callback: (val) => '$' + (val >= 1000 ? (val / 1000).toFixed(0) + 'k' : val)
                    }
                }
            }
        }
    });
}

// 6-Month Forecast Dual-Series Line Chart
function renderForecastChart(historicalRecent, forecastData) {
    const ctx = document.getElementById('forecastChart');
    if (!ctx || !forecastData) return;

    const histLabels = historicalRecent ? historicalRecent.dates : [];
    const histValues = historicalRecent ? historicalRecent.sales : [];

    const forecastLabels = forecastData.map(item => item.Date || `${item.Year}-${String(item.Month).padStart(2, '0')}`);
    const forecastValues = forecastData.map(item => item['Forecasted Sales']);

    // Combine labels seamlessly
    const allLabels = [...histLabels, ...forecastLabels];
    
    // Historical series: has values for hist, null for future
    const historicalSeries = [...histValues, ...forecastLabels.map(() => null)];
    
    // Forecast series: bridge from last historical point to forecast points
    const lastHistVal = histValues.length > 0 ? histValues[histValues.length - 1] : null;
    const forecastSeries = [...histLabels.slice(0, -1).map(() => null), lastHistVal, ...forecastValues];

    new Chart(ctx, {
        type: 'line',
        data: {
            labels: allLabels,
            datasets: [
                {
                    label: 'Historical Sales',
                    data: historicalSeries,
                    borderColor: '#94a3b8',
                    backgroundColor: 'rgba(148, 163, 184, 0.05)',
                    borderWidth: 2,
                    pointRadius: 4,
                    pointBackgroundColor: '#94a3b8',
                    tension: 0.3
                },
                {
                    label: '6-Month Forecast',
                    data: forecastSeries,
                    borderColor: '#6366f1',
                    backgroundColor: 'rgba(99, 102, 241, 0.12)',
                    borderWidth: 3,
                    borderDash: [6, 4],
                    pointRadius: 5,
                    pointBackgroundColor: '#6366f1',
                    pointBorderColor: '#ffffff',
                    pointBorderWidth: 2,
                    tension: 0.3
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { intersect: false, mode: 'index' },
            plugins: {
                legend: {
                    position: 'top',
                    labels: { color: '#f8fafc', font: { size: 12, weight: '600' } }
                },
                tooltip: {
                    backgroundColor: '#131b2e',
                    borderColor: 'rgba(255,255,255,0.1)',
                    borderWidth: 1,
                    padding: 12,
                    callbacks: {
                        label: (context) => {
                            if (context.raw !== null && context.raw !== undefined) {
                                return ` ${context.dataset.label}: ${formatCurrency(context.raw)}`;
                            }
                            return null;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(255, 255, 255, 0.04)' },
                    ticks: { maxRotation: 45 }
                },
                y: {
                    grid: { color: 'rgba(255, 255, 255, 0.04)' },
                    ticks: {
                        callback: (val) => '$' + (val >= 1000 ? (val / 1000).toFixed(0) + 'k' : val)
                    }
                }
            }
        }
    });
}

// Yearly Sales Comparison Bar Chart
function renderYearlySalesChart(yearlyData) {
    const ctx = document.getElementById('yearlySalesChart');
    if (!ctx || !yearlyData) return;

    new Chart(ctx, {
        type: 'bar',
        data: {
            labels: yearlyData.years || [],
            datasets: [{
                label: 'Yearly Total ($)',
                data: yearlyData.sales || [],
                backgroundColor: [
                    'rgba(99, 102, 241, 0.8)',
                    'rgba(6, 182, 212, 0.8)',
                    'rgba(16, 185, 129, 0.8)',
                    'rgba(245, 158, 11, 0.8)',
                    'rgba(139, 92, 246, 0.8)'
                ],
                borderRadius: 8,
                borderSkipped: false
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#131b2e',
                    padding: 12,
                    callbacks: {
                        label: (ctx) => ` Sales: ${formatCurrency(ctx.parsed.y)}`
                    }
                }
            },
            scales: {
                x: { grid: { display: false } },
                y: {
                    grid: { color: 'rgba(255, 255, 255, 0.04)' },
                    ticks: {
                        callback: (val) => '$' + (val >= 1000 ? (val / 1000).toFixed(0) + 'k' : val)
                    }
                }
            }
        }
    });
}

// Quarterly Sales Doughnut / Polar Chart
function renderQuarterlySalesChart(quarterlyData) {
    const ctx = document.getElementById('quarterlySalesChart');
    if (!ctx || !quarterlyData) return;

    new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: quarterlyData.quarters ? quarterlyData.quarters.map(q => `Q${q}`) : ['Q1', 'Q2', 'Q3', 'Q4'],
            datasets: [{
                data: quarterlyData.sales || [],
                backgroundColor: [
                    '#6366f1',
                    '#06b6d4',
                    '#10b981',
                    '#f59e0b'
                ],
                borderWidth: 2,
                borderColor: '#131b2e'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'bottom', labels: { color: '#94a3b8', font: { size: 11 } } },
                tooltip: {
                    backgroundColor: '#131b2e',
                    padding: 12,
                    callbacks: {
                        label: (ctx) => ` ${ctx.label}: ${formatCurrency(ctx.parsed)}`
                    }
                }
            },
            cutout: '70%'
        }
    });
}

// Category Sales Chart
function renderCategorySalesChart(catData) {
    const ctx = document.getElementById('categorySalesChart');
    if (!ctx || !catData) return;

    new Chart(ctx, {
        type: 'bar',
        data: {
            labels: catData.labels || [],
            datasets: [{
                label: 'Sales ($)',
                data: catData.sales || [],
                backgroundColor: 'rgba(6, 182, 212, 0.75)',
                borderRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            indexAxis: 'y',
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#131b2e',
                    padding: 10,
                    callbacks: {
                        label: (ctx) => ` Sales: ${formatCurrency(ctx.parsed.x)}`
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(255, 255, 255, 0.04)' },
                    ticks: {
                        callback: (val) => '$' + (val >= 1000 ? (val / 1000).toFixed(0) + 'k' : val)
                    }
                },
                y: { grid: { display: false } }
            }
        }
    });
}

// Feature Importance Horizontal Bar Chart
function renderFeatureImportanceChart(fiData) {
    const ctx = document.getElementById('featureImportanceChart');
    if (!ctx || !fiData) return;

    new Chart(ctx, {
        type: 'bar',
        data: {
            labels: fiData.features || [],
            datasets: [{
                label: 'Relative Importance',
                data: fiData.importances ? fiData.importances.map(v => (v * 100).toFixed(2)) : [],
                backgroundColor: [
                    '#6366f1',
                    '#818cf8',
                    '#06b6d4',
                    '#10b981',
                    '#f59e0b',
                    '#64748b'
                ],
                borderRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            indexAxis: 'y',
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#131b2e',
                    padding: 10,
                    callbacks: {
                        label: (ctx) => ` Importance: ${ctx.parsed.x}%`
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(255, 255, 255, 0.04)' },
                    ticks: {
                        callback: (val) => `${val}%`
                    }
                },
                y: { grid: { display: false } }
            }
        }
    });
}

// Smooth scrolling and active sidebar section link indicator
function initSmoothScroll() {
    const navLinks = document.querySelectorAll('.sidebar-nav .nav-link');
    const sections = document.querySelectorAll('section[id]');

    window.addEventListener('scroll', () => {
        let current = '';
        const scrollPos = window.pageYOffset + 120;

        sections.forEach(section => {
            const sectionTop = section.offsetTop;
            const sectionHeight = section.offsetHeight;
            if (scrollPos >= sectionTop && scrollPos < sectionTop + sectionHeight) {
                current = section.getAttribute('id');
            }
        });

        navLinks.forEach(link => {
            link.classList.remove('active');
            if (link.getAttribute('href') === `#${current}`) {
                link.classList.add('active');
            }
        });
    });
}

// Toast notification helper
function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `alert alert-${type}`;
    toast.style.position = 'fixed';
    toast.style.bottom = '24px';
    toast.style.right = '24px';
    toast.style.zIndex = '9999';
    toast.style.boxShadow = '0 10px 30px rgba(0,0,0,0.5)';
    toast.style.maxWidth = '360px';
    toast.innerHTML = `<i class="fas fa-info-circle"></i> <span>${message}</span>`;
    document.body.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateY(10px)';
        toast.style.transition = 'all 0.3s ease';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}
