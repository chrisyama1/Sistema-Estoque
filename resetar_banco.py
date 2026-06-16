import os
import sys
from datetime import datetime, timezone

# Fechar qualquer conexão existente
try:
    from app import app, db
except:
    pass

# Apagar o banco manualmente
db_path = 'estoque.db'
if os.path.exists(db_path):
    os.remove(db_path)
    print(f"✅ Banco '{db_path}' removido")

# Agora importar o app com o modelo atualizado
from app import app, db
from werkzeug.security import generate_password_hash

with app.app_context():
    # Recriar todas as tabelas
    db.create_all()
    print("✅ Tabelas recriadas com a nova estrutura")
    
    # Importar o modelo Usuario
    from app import Usuario
    
    # Criar usuário admin
    admin = Usuario(
        nome='Administrador',
        email='admin@estoque.com',
        senha=generate_password_hash('admin123'),
        tipo='administrador',
        created_at=datetime.now(timezone.utc),
        ativo=True
    )
    db.session.add(admin)
    db.session.commit()
    print("✅ Usuário admin criado: admin@estoque.com / admin123")
    
    print("\n🎯 Banco de dados resetado com sucesso!")