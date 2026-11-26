// static/js/dashboard.js

document.addEventListener("DOMContentLoaded", function () {

    const contentArea = document.getElementById('main-content-area');

    new bootstrap.Tooltip(document.body, {
    selector: '[data-bs-toggle="tooltip"]',
    container: 'body'   // évite de casser l'alignement du .btn-group
    });

    let currentId = null;
    let currentType = null;  // Pour les remises, on garde le type de remise en mémoire
    let currentAction = null;
    
    // === NAVIGATION SIDEBAR ===
    document.querySelectorAll('#sidebar-nav .nav-link').forEach(link => {
        link.addEventListener('click', function (e) {
            e.preventDefault();
            document.querySelectorAll('#sidebar-nav .nav-link').forEach(l => l.classList.remove('active'));
            this.classList.add('active');

            const page = this.getAttribute('data-page');

            if (page === 'dashboard') {
                window.location.reload(); // Retour au dashboard complet
            } else if (page === 'products') {
                loadProductsContent();
            } else if (page === 'cashiers') {
                // NOUVEAU : Appel de la fonction pour les caissiers
                loadCashiersContent(); 
            } else if (page === 'remises') {
                loadRemisesContent();  // ← NOUVEAU
            }
        });
    });

    // ces fonctions qui commencent par load sont celles qui permettent d'afficher les pages à droites lorsqu'on clique sur les boutons de la sidebar
    // === CHARGER LA SECTION PRODUITS ===
    function loadProductsContent() {
        contentArea.innerHTML = `
            <h4 class="mb-4">Gestion des Produits</h4>
            <div class="d-flex justify-content-between align-items-center mb-3">
                <h5>Liste des produits</h5>
                <button id="addProductBtn" class="btn btn-success">
                    <i class="bi bi-plus-circle"></i> Ajouter un produit
                </button>
            </div>

            <!--  Modale Bootstrap -->
            <div class="modal fade" id="productModal" tabindex="-1">
              <div class="modal-dialog">
                <div class="modal-content">
                  <div class="modal-header">
                    <h5 class="modal-title" id="modalTitle"></h5>
                    <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                  </div>
                  <div class="modal-body" id="modalBody">
                    <!-- le formulaire sera chargé ici en AJAX -->
                  </div>
                </div>
              </div>
            </div>

            <div class="card">
                <div class="card-body">
                    <table class="table table-hover" id="productTable">
                        <thead>
                            <tr>
                                <th>Nom Produit</th>
                                <th>Code-barres</th>
                                <th>Prix</th>
                                <th>Stock</th>
                                <th>Catégorie</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody id="products-tbody">
                            <!-- Chargé via AJAX -->
                        </tbody>
                    </table>
                </div>
            </div>
        `;

        loadProductsTable();
        setupProductEvents();
    }

    // Charger les produits (AJAX)
    function loadProductsTable() {
        fetch('/easyMarketProducts/produits/list/')   // ← URL en dur pour l'instant
            .then(response => response.text())
            .then(html => {
                document.getElementById('products-tbody').innerHTML = html;
            })
            .catch(err => console.error("Erreur chargement produits:", err));
    }

    // Initialiser les boutons Ajouter / Modifier / Supprimer
    function setupProductEvents() {
        // Ajouter un produit
        document.getElementById('addProductBtn').addEventListener('click', () => {
            currentAction = 'add';
            fetch('/easyMarketProducts/produits/add-product/')
                .then(r => r.text())
                .then(html => showModal(html, 'Ajouter un produit'));
        });
        // Les boutons Modifier et Supprimer seront gérés avec event delegation (plus bas)
    }

    function setupRemiseEvents() {     
        // === BOUTON AJOUTER REMISE ===
        document.getElementById('addRemiseBtn').addEventListener('click', () => {
            currentAction = 'addRemise';
            fetch('/easyMarketProducts/remises/create/')
                .then(r => r.text())
                .then(html => showModal(html, 'Nouvelle remise'));
        });

        // Les boutons Modifier et Supprimer seront gérés avec event delegation (plus bas)
    }

// === CHARGER LA SECTION CAISSIERS ===
    function loadCashiersContent() {
        // 1. On injecte le squelette de la page (Titre + Tableau vide)
        contentArea.innerHTML = `
            <h4 class="mb-5"><i class="bi bi-people"></i> Suivi des Caissiers</h4>
            
            <div class="card shadow-sm">
                <div class="card-body">
                    <table class="table table-hover align-middle" id="cashierTable">
                        <thead class="table-light">
                            <tr>
                                <th>Nom d'utilisateur</th>
                                <th>État</th>
                                <th>Caisse actuelle</th>
                                <th>Heure de connexion</th>
                                <th>Heure de deconnexion</th>
                                <th class="text-end">Fond à l'ouverture</th>
                                <th class="text-end">Fond à la clôture</th>
                                <th class="text-end">Chiffre d'affaires</th>
                            </tr>
                        </thead>
                        <tbody id="caissiers-tbody">
                            <tr><td colspan="8" class="text-center">Chargement des données...</td></tr>
                        </tbody>
                    </table>
                </div>
            </div>
        `;

        // 2. On lance la requête AJAX pour remplir le tableau
        loadCashiersTable();
    }

    // Requête AJAX pour récupérer les caissiers
    function loadCashiersTable() {
        fetch('/easyMarketProducts/caissiers/list/') 
            .then(response => {
                if (!response.ok) throw new Error("Erreur réseau");
                return response.text();
            })
            .then(html => {
                document.getElementById('caissiers-tbody').innerHTML = html;
            })
            .catch(err => {
                console.error("Erreur chargement caissiers:", err);
                document.getElementById('caissiers-tbody').innerHTML = `<tr><td colspan="8" class="text-danger text-center">Erreur lors du chargement des données.</td></tr>`;
            });
    }

    // Fonction modale réutilisable
    function showModal(html, title) {
        document.getElementById('modalTitle').textContent = title;
        document.getElementById('modalBody').innerHTML = html;
        new bootstrap.Modal(document.getElementById('productModal')).show();

        // Initialiser le formulaire dynamique après chargement
        if (typeof initRemiseForm === 'function') {
            setTimeout(function() {
                initRemiseForm();
            }, 150);
        }
    }

    // Event delegation pour les boutons Modifier / Supprimer (important !)
    document.addEventListener('click', function (e) {
        // Ferme l'infobulle du bouton cliqué (sinon elle reste figée derrière la modale)
        const hideTooltip = (btn) => bootstrap.Tooltip.getInstance(btn)?.hide();

        // --- Produits ---
        const updateProductBtn = e.target.closest('.updateProductBtn');
        if (updateProductBtn) {
            const id = updateProductBtn.dataset.id;
            currentAction = 'update';
            currentId = id;
            hideTooltip(updateProductBtn);
            fetch(`/easyMarketProducts/produits/${id}/modifier/`)
                .then(r => r.text())
                .then(html => showModal(html, 'Modifier le produit'));
            return;
        }

        const deleteProductBtn = e.target.closest('.deleteProductBtn');
        if (deleteProductBtn) {
            const id = deleteProductBtn.dataset.id;
            currentAction = 'delete';
            currentId = id;
            hideTooltip(deleteProductBtn);
            fetch(`/easyMarketProducts/produits/${id}/supprimer/`)
                .then(r => r.text())
                .then(html => showModal(html, 'Supprimer le produit'));
            return;
        }

        // --- Remises ---
        const updateRemiseBtn = e.target.closest('.updateRemiseBtn');
        if (updateRemiseBtn) {
            currentId = updateRemiseBtn.dataset.id;
            currentType = updateRemiseBtn.dataset.type;          // ← nouveau
            currentAction = 'updateRemise';
            hideTooltip(updateRemiseBtn);
            fetch(`/easyMarketProducts/remises/${currentType}/${currentId}/edit/`)
                .then(r => r.text())
                .then(html => showModal(html, 'Modifier la remise'));
            return;
        }

        const deleteRemiseBtn = e.target.closest('.deleteRemiseBtn');
        if (deleteRemiseBtn) {
            currentId = deleteRemiseBtn.dataset.id;
            currentType = deleteRemiseBtn.dataset.type;          // ← nouveau
            currentAction = 'deleteRemise';
            hideTooltip(deleteRemiseBtn);
            fetch(`/easyMarketProducts/remises/${currentType}/${currentId}/delete/`)
                .then(r => r.text())
                .then(html => showModal(html, 'Supprimer la remise'));
            return;
        }
    });

    
    // ====================== SOUMISSION FORMULAIRE ======================
    document.addEventListener('submit', function (e) {
        if (e.target.tagName === 'FORM') {
            e.preventDefault();

            let url;
            if (currentAction === 'add') {
                url = "/easyMarketProducts/produits/add-product/";
            } else if (currentAction === 'addRemise') {
                url = '/easyMarketProducts/remises/create/';
            } else if (currentAction === 'updateRemise') {
                url = `/easyMarketProducts/remises/${currentType}/${currentId}/edit/`;
            } else if (currentAction === 'deleteRemise') {
                url = `/easyMarketProducts/remises/${currentType}/${currentId}/delete/`;
            } else if (currentAction === 'update') {
                url = `/easyMarketProducts/produits/${currentId}/modifier/`;
            } else if (currentAction === 'delete') {
                url = `/easyMarketProducts/produits/${currentId}/supprimer/`;
            }

            const formData = new FormData(e.target);

            fetch(url, {
                method: 'POST',
                body: formData,
                headers: {
                    'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value
                }
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    // 1. Fermer proprement la modale Bootstrap 5 existante
                    const modalEl = document.getElementById('productModal');
                    const modalInstance = bootstrap.Modal.getInstance(modalEl);
                    if (modalInstance) {
                        modalInstance.hide();
                    }
                    // 2. Afficher le message de succès
                    alert(
                        currentAction === 'add' ? 'Produit ajouté avec succès !' :
                        currentAction === 'addRemise' ? 'Remise ajoutée avec succès !' :
                        currentAction === 'updateRemise' ? 'Remise modifiée avec succès !' :
                        currentAction === 'deleteRemise' ? 'Remise supprimée avec succès !' :
                        currentAction === 'update' ? 'Produit modifié avec succès !' :
                        'Produit supprimé avec succès !'
                    );
                    // Recharger la page pour mettre à jour le tableau
                    // location.reload();
                    // On met juste à jour le tableau en rappelant ta fonction AJAX
                    if (currentAction === 'add' || currentAction === 'update'){
                        loadProductsTable();
                    }
                    else if (currentAction === 'addRemise' || currentAction === 'updateRemise' || currentAction === 'deleteRemise') {
                        loadRemisesTable();
                    } else {
                        loadProductsTable();
                    }
                } else {
                    document.getElementById('modalBody').innerHTML = data.errors || 'Erreur inattendue';
                }
            })
            .catch(() => alert("Une erreur est survenue."));
        }
    }); 


    // ============================================================
    // FONCTIONS POUR CHARGER LA SECTION REMISES
    // ============================================================
    function loadRemisesContent() {
        contentArea.innerHTML = `
            <h4 class="mb-4"><i class="bi bi-tags"></i> Gestion des Remises</h4>

            <div class="d-flex justify-content-between align-items-center mb-3">
                <h5>Liste des remises</h5>
                <button id="addRemiseBtn" class="btn btn-success">
                    <i class="bi bi-plus-circle"></i> Nouvelle remise
                </button>
            </div>

            <!--  Modale Bootstrap pour les remises -->
            <div class="modal fade" id="productModal" tabindex="-1">
                <div class="modal-dialog modal-lg">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title" id="modalTitle">Nouvelle remise</h5>
                            <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                        </div>
                        <div class="modal-body" id="modalBody">
                            <!-- Le formulaire sera chargé ici en AJAX -->
                        </div>
                    </div>
                </div>
            </div>

            <!-- Tableau des remises -->
            <div class="card">
                <div class="card-body">
                    <table class="table table-hover" id="remiseTable">
                        <thead>
                            <tr>
                                <th>Nom</th>
                                <th>Type</th>
                                <th>Valeur</th>
                                <th>Période</th>
                                <th>Statut</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody id="remises-tbody">
                            <tr><td colspan="6" class="text-center">Chargement des remises...</td></tr>
                        </tbody>
                    </table>
                </div>
            </div>
        `;

        // Charger la liste des remises
        loadRemisesTable();
        setupRemiseEvents()
        
    }

    // ============================================================
    // CHARGER LA LISTE DES REMISES (AJAX)
    // ============================================================
    function loadRemisesTable() {
        fetch('/easyMarketProducts/remises/list/')
            .then(response => response.text())
            .then(html => {
                document.getElementById('remises-tbody').innerHTML = html;
            })
            .catch(err => {
                console.error("Erreur chargement remises:", err);
                document.getElementById('remises-tbody').innerHTML = 
                    `<tr><td colspan="6" class="text-danger text-center">Erreur lors du chargement des données.</td></tr>`;
            });
    }


    // =============================================================================
    // INITIALISATION DU FORMULAIRE DYNAMIQUE DANS LE CADRE DE L'AJOUT D'UNE REMISE
    // =============================================================================
    function initRemiseForm() {
        const typeSelect = document.getElementById('id_type_remise');
        const dynamicFields = document.getElementById('dynamic-fields');

        if (!typeSelect) return;

        // Présent uniquement en modification (cf. remise_form.html)
        const remiseId = document.querySelector('#remiseForm input[name="remise_id"]')?.value;
        // Type de la remise au moment de l'ouverture du formulaire
        const initialType = typeSelect.value;

        function loadDynamicFields(type) {
            if (!type) {
                dynamicFields.innerHTML = '<p class="text-muted">Sélectionnez un type de remise</p>';
                return;
            }

            let url = `/easyMarketProducts/remises/get-form/?type=${type}`;
            // On envoie l'id seulement si on n'a pas changé de type
            if (remiseId && type === initialType) {
                url += `&id=${remiseId}`;
            }

            fetch(url)
                .then(response => response.text())
                .then(html => {
                    dynamicFields.innerHTML = html;
                    initProductSelection();
                })
                .catch(err => {
                    console.error("Erreur chargement champs dynamiques:", err);
                    dynamicFields.innerHTML = '<p class="text-danger">Erreur lors du chargement du formulaire.</p>';
                });
        }

        typeSelect.addEventListener('change', function () {
            loadDynamicFields(this.value);
        });

        if (typeSelect.value) {
            loadDynamicFields(typeSelect.value);
        }
    }

    // ============================================================
    // INITIALISATION DE LA SÉLECTION DES PRODUITS
    // ============================================================
    function initProductSelection() {
        // Recherche de produits
        const searchInput = document.getElementById('search-product');
        const resultsContainer = document.getElementById('product-search-results');
        const selectedContainer = document.getElementById('selected-products-list');
        const selectedIdsField = document.getElementById('selected-product-ids');

        if (!searchInput) return;

        let selectedProducts = [];
        let searchTimeout;

        // Charger les produits sélectionnés initialement
        if (selectedIdsField && selectedIdsField.value) {
            const ids = selectedIdsField.value.split(',').filter(id => id);
            // Récupérer les infos des produits déjà sélectionnés
            fetch(`/easyMarketProducts/remises/get-products/?ids=${ids.join(',')}`)
                .then(response => response.json())
                .then(data => {
                    selectedProducts = data.results;
                    renderSelectedProducts();
                });
        }

        // Recherche en temps réel
        searchInput.addEventListener('input', function() {
            clearTimeout(searchTimeout);
            const term = this.value.trim();

            if (term.length < 2) {
                resultsContainer.innerHTML = '';
                return;
            }

            searchTimeout = setTimeout(() => {
                const categoryId = document.getElementById('category-filter')?.value || 'all';
                fetch(`/easyMarketProducts/remises/search-products/?q=${encodeURIComponent(term)}&category_id=${categoryId}`)
                    .then(response => response.json())
                    .then(data => {
                        renderSearchResults(data.results);
                    })
                    .catch(err => console.error(err));
            }, 300);
        });

        // Filtrer par catégorie
        const categoryFilter = document.getElementById('category-filter');
        if (categoryFilter) {
            categoryFilter.addEventListener('change', function() {
                const term = searchInput.value.trim();
                if (term.length >= 2) {
                    const categoryId = this.value;
                    fetch(`/easyMarketProducts/remises/search-products/?q=${encodeURIComponent(term)}&category_id=${categoryId}`)
                        .then(response => response.json())
                        .then(data => {
                            renderSearchResults(data.results);
                        });
                }
            });
        }

        function renderSearchResults(products) {
            if (!products || products.length === 0) {
                resultsContainer.innerHTML = '<p class="text-muted">Aucun produit trouvé</p>';
                return;
            }

            let html = '<ul class="list-group">';
            products.forEach(p => {
                const isSelected = selectedProducts.some(sp => sp.id === p.id);
                html += `
                    <li class="list-group-item d-flex justify-content-between align-items-center">
                        <div>
                            <strong>${p.name}</strong>
                            <span class="text-muted ms-2">${p.barcode}</span>
                            <span class="badge bg-primary ms-2">${p.price}€</span>
                            <span class="badge bg-secondary ms-2">${p.category_name || 'Sans catégorie'}</span>
                        </div>
                        <button class="btn btn-sm ${isSelected ? 'btn-danger' : 'btn-success'} select-product-btn" 
                                data-id="${p.id}" 
                                data-name="${p.name}" 
                                data-barcode="${p.barcode}" 
                                data-price="${p.price}">
                            ${isSelected ? 'Retirer' : 'Ajouter'}
                        </button>
                    </li>
                `;
            });
            html += '</ul>';
            resultsContainer.innerHTML = html;

            // Événements sur les boutons d'ajout/suppression
            document.querySelectorAll('.select-product-btn').forEach(btn => {
                btn.addEventListener('click', function() {
                    const product = {
                        id: parseInt(this.dataset.id),
                        name: this.dataset.name,
                        barcode: this.dataset.barcode,
                        price: parseFloat(this.dataset.price)
                    };

                    const isSelected = selectedProducts.some(p => p.id === product.id);
                    if (isSelected) {
                        selectedProducts = selectedProducts.filter(p => p.id !== product.id);
                    } else {
                        selectedProducts.push(product);
                    }

                    renderSelectedProducts();
                    renderSearchResults(products); // Rafraîchir les résultats
                    updateSelectedIds();
                });
            });
        }

        function renderSelectedProducts() {
            if (!selectedContainer) return;

            if (selectedProducts.length === 0) {
                selectedContainer.innerHTML = '<p class="text-muted">Aucun produit sélectionné</p>';
                return;
            }

            let html = '<div class="selected-products-list">';
            selectedProducts.forEach(p => {
                html += `
                    <span class="badge bg-success m-1 p-2">
                        ${p.name} (${p.price}€)
                        <button type="button" class="btn-close btn-close-white ms-2 remove-selected-btn" 
                                style="font-size: 10px;" data-id="${p.id}"></button>
                    </span>
                `;
            });
            html += '</div>';
            selectedContainer.innerHTML = html;

            // Événements sur les boutons de suppression des sélectionnés
            document.querySelectorAll('.remove-selected-btn').forEach(btn => {
                btn.addEventListener('click', function() {
                    const id = parseInt(this.dataset.id);
                    selectedProducts = selectedProducts.filter(p => p.id !== id);
                    renderSelectedProducts();
                    updateSelectedIds();
                    // Rafraîchir les résultats de recherche si ouverts
                    const searchTerm = document.getElementById('search-product')?.value.trim() || '';
                    if (searchTerm.length >= 2) {
                        const categoryId = document.getElementById('category-filter')?.value || 'all';
                        fetch(`/easyMarketProducts/remises/search-products/?q=${encodeURIComponent(searchTerm)}&category_id=${categoryId}`)
                            .then(response => response.json())
                            .then(data => renderSearchResults(data.results));
                    }
                });
            });
        }

        function updateSelectedIds() {
            if (selectedIdsField) {
                selectedIdsField.value = selectedProducts.map(p => p.id).join(',');
            }
        }
    }
    // ============================================================
    // FONCTIONS POUR CHARGER LA SECTION REMISES
    // ============================================================


});


