// static/js/dashboard.js
document.addEventListener('DOMContentLoaded', function () {
    let currentId = null;
    let currentAction = null;
    const modal = new bootstrap.Modal(document.getElementById('productModal'));

    // ====================== AJOUTER ======================
    document.getElementById('addProductBtn').addEventListener('click', function () {
        currentAction = 'add';
        document.getElementById('modalTitle').textContent = 'Ajouter un produit';

        fetch("{% url 'EasyMarketProducts:add_product' %}")
            .then(response => response.text())
            .then(html => {
                document.getElementById('modalBody').innerHTML = html;
                modal.show();
            });
    });

    // ====================== MODIFIER ======================
    document.querySelectorAll('.updateProductBtn').forEach(btn => {
        btn.addEventListener('click', function () {
            currentAction = 'update';
            currentId = this.getAttribute('data-id');
            document.getElementById('modalTitle').textContent = 'Modifier le produit';

            const url = `/easyMarketProducts/produits/${currentId}/modifier/`;
            fetch(url)
                .then(response => response.text())
                .then(html => {
                    document.getElementById('modalBody').innerHTML = html;
                    modal.show();
                });
        });
    });

    // ====================== SUPPRIMER ======================
    document.querySelectorAll('.deleteProductBtn').forEach(btn => {
        btn.addEventListener('click', function () {
            currentAction = 'delete';
            currentId = this.getAttribute('data-id');
            document.getElementById('modalTitle').textContent = 'Supprimer le produit';

            const url = `/easyMarketProducts/produits/${currentId}/supprimer/`;
            fetch(url)
                .then(response => response.text())
                .then(html => {
                    document.getElementById('modalBody').innerHTML = html;
                    modal.show();
                });
        });
    });

    // ====================== SOUMISSION FORMULAIRE ======================
    document.addEventListener('submit', function (e) {
        if (e.target.tagName === 'FORM') {
            e.preventDefault();

            let url;
            if (currentAction === 'add') {
                url = "{% url 'EasyMarketProducts:add_product' %}";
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
                    modal.hide();
                    alert(
                        currentAction === 'add' ? 'Produit ajouté avec succès !' :
                        currentAction === 'update' ? 'Produit modifié avec succès !' :
                        'Produit supprimé avec succès !'
                    );
                    // Recharger la page pour mettre à jour le tableau
                    location.reload();
                } else {
                    document.getElementById('modalBody').innerHTML = data.errors || 'Erreur inattendue';
                }
            })
            .catch(() => alert("Une erreur est survenue."));
        }
    });
});