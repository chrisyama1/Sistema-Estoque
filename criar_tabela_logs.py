from app import app, db
from app import LogAuditoria

with app.app_context():
    db.create_all()
    print("✅ Tabela 'logs_auditoria' criada/verificada!")
    
    # Verificar se a tabela foi criada
    from sqlalchemy import inspect
    inspector = inspect(db.engine)
    if 'logs_auditoria' in inspector.get_table_names():
        print("✅ Tabela 'logs_auditoria' existe!")
    else:
        print("❌ Erro: Tabela 'logs_auditoria' não foi criada!")