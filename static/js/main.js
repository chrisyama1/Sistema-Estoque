// ============================================
// SISTEMA DE ESTOQUE - JAVASCRIPT PERSONALIZADO
// ============================================

document.addEventListener('DOMContentLoaded', function() {
    console.log('📦 Sistema de Estoque carregado!');
    
    // ---------- INITIALIZE TOOLTIPS ----------
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });
    
    // ---------- AUTO-DISMISS ALERTS ----------
    const alerts = document.querySelectorAll('.alert:not(.alert-permanent)');
    alerts.forEach(function(alert) {
        setTimeout(function() {
            const closeBtn = alert.querySelector('.btn-close');
            if (closeBtn) {
                closeBtn.click();
            }
        }, 5000);
    });
    
    // ---------- CONFIRM DELETE ----------
    const deleteButtons = document.querySelectorAll('.btn-delete-confirm');
    deleteButtons.forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            if (!confirm('⚠️ Tem certeza que deseja excluir este item?')) {
                e.preventDefault();
            }
        });
    });
    
    // ---------- FILTER TABLES ----------
    const searchInput = document.getElementById('searchTable');
    if (searchInput) {
        searchInput.addEventListener('keyup', function() {
            const filter = this.value.toLowerCase();
            const table = this.closest('.card').querySelector('table');
            const rows = table.querySelectorAll('tbody tr');
            
            rows.forEach(function(row) {
                const text = row.textContent.toLowerCase();
                row.style.display = text.includes(filter) ? '' : 'none';
            });
        });
    }
    
    // ---------- MASK INPUTS ----------
    // Máscara para CNPJ
    const cnpjInputs = document.querySelectorAll('input[name="cnpj"]');
    cnpjInputs.forEach(function(input) {
        input.addEventListener('input', function(e) {
            let value = this.value.replace(/\D/g, '');
            if (value.length <= 14) {
                value = value.replace(/(\d{2})(\d)/, '$1.$2');
                value = value.replace(/(\d{3})(\d)/, '$1.$2');
                value = value.replace(/(\d{3})(\d)/, '$1/$2');
                value = value.replace(/(\d{4})(\d)/, '$1-$2');
                this.value = value;
            }
        });
    });
    
    // Máscara para Telefone
    const phoneInputs = document.querySelectorAll('input[name="telefone"]');
    phoneInputs.forEach(function(input) {
        input.addEventListener('input', function(e) {
            let value = this.value.replace(/\D/g, '');
            if (value.length <= 11) {
                if (value.length > 10) {
                    value = value.replace(/(\d{2})(\d{5})(\d{4})/, '($1) $2-$3');
                } else {
                    value = value.replace(/(\d{2})(\d{4})(\d{4})/, '($1) $2-$3');
                }
                this.value = value;
            }
        });
    });
    
    // Máscara para Valor
    const valorInputs = document.querySelectorAll('input[name*="valor"], input[name*="preco"]');
    valorInputs.forEach(function(input) {
        input.addEventListener('input', function(e) {
            let value = this.value.replace(/\D/g, '');
            if (value) {
                value = (parseFloat(value) / 100).toFixed(2);
                this.value = value;
            }
        });
    });
});

// ---------- FUNÇÕES GLOBAIS ----------

// Adicionar item dinâmico
function adicionarItem(containerId, templateClass) {
    const container = document.getElementById(containerId);
    if (!container) return;
    
    const template = container.querySelector('.' + templateClass);
    if (!template) return;
    
    const newItem = template.cloneNode(true);
    newItem.querySelectorAll('input, select').forEach(function(input) {
        if (input.type !== 'hidden') {
            input.value = '';
        }
        if (input.tagName === 'SELECT') {
            input.selectedIndex = 0;
        }
    });
    
    container.appendChild(newItem);
}

// Remover item dinâmico
function removerItem(btn, containerId, minItems = 1) {
    const container = document.getElementById(containerId);
    if (!container) return;
    
    const items = container.querySelectorAll('.item-entrada, .item-saida');
    if (items.length > minItems) {
        btn.closest('.item-entrada, .item-saida').remove();
    } else {
        showNotification('Deve haver pelo menos um item.', 'warning');
    }
}

// Mostrar notificação
function showNotification(message, type = 'info') {
    const colors = {
        success: '#22c55e',
        error: '#ef4444',
        warning: '#f59e0b',
        info: '#3b82f6'
    };
    
    const notification = document.createElement('div');
    notification.className = 'notification ' + type;
    notification.innerHTML = `
        <div style="display: flex; align-items: center; gap: 12px;">
            <i class="bi bi-${type === 'success' ? 'check-circle' : type === 'error' ? 'x-circle' : type === 'warning' ? 'exclamation-triangle' : 'info-circle'}" 
               style="color: ${colors[type]}; font-size: 24px;"></i>
            <span>${message}</span>
        </div>
    `;
    notification.style.borderLeft = `4px solid ${colors[type]}`;
    
    document.body.appendChild(notification);
    
    setTimeout(function() {
        notification.classList.add('show');
    }, 100);
    
    setTimeout(function() {
        notification.classList.remove('show');
        setTimeout(function() {
            notification.remove();
        }, 400);
    }, 4000);
}

// Formatar moeda
function formatCurrency(value) {
    return new Intl.NumberFormat('pt-BR', {
        style: 'currency',
        currency: 'BRL'
    }).format(value);
}

// Formatar data
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('pt-BR', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
    });
}

// Gerar número aleatório (para simulação)
function generateRandomId() {
    return Math.floor(Math.random() * 10000);
}

// Validar quantidade
function validarQuantidade(input) {
    const value = parseInt(input.value);
    if (isNaN(value) || value < 1) {
        input.value = 1;
        showNotification('A quantidade deve ser maior que zero.', 'warning');
    }
}

// Validar valor
function validarValor(input) {
    const value = parseFloat(input.value);
    if (isNaN(value) || value < 0) {
        input.value = 0;
        showNotification('O valor deve ser maior ou igual a zero.', 'warning');
    }
}