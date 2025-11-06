from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from functools import wraps
import os
import json

# Initialisation de l'application Flask
app = Flask(__name__)

# ==================== CHARGEMENT DE LA CONFIGURATION JSON ====================

def load_json_config(filename):
    """Charger un fichier de configuration JSON"""
    try:
        # Tenter de lire le fichier à la racine du dossier de l'application
        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Attention: {filename} non trouvé. Utilisation des valeurs par défaut.")
        # Simuler un fichier config.json par défaut si non trouvé
        return {
            "database": {"host": "localhost", "name": "ong_adjahi"},
            "security": {"session_lifetime_hours": 3},
            "pagination": {"items_per_page": 20},
            "zones": ["Grand-Bassam", "Bonoua", "Abidjan"],
            "cpn_types": ["CPN1", "CPN2", "CPN3", "CPN4", "CPN5+"],
            "arv_regimens": ["TDF/3TC/DTG", "TDF/3TC/EFV", "AZT/3TC/NVP"]
        }
    except Exception as e:
        print(f"Erreur lors du chargement de la configuration: {e}")
        return {}


# Charger la configuration
app_config = load_json_config('config.json')

# Configuration Flask depuis config.json ou variables d'environnement
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
# Utiliser la configuration du fichier package.json pour la DB par défaut si pas dans config.json ou ENV
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL') or \
    f"mysql+pymysql://root:@localhost/ong_adjahi"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ECHO'] = app_config.get('database', {}).get('echo', False)
app.config['SQLALCHEMY_POOL_SIZE'] = app_config.get('database', {}).get('pool_size', 10)
app.config['SQLALCHEMY_POOL_RECYCLE'] = app_config.get('database', {}).get('pool_recycle', 3600)
# La config 'MAX_CONTENT_LENGTH' et 'UPLOAD_FOLDER' peut rester pour l'extensibilité
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=app_config.get('security', {}).get('session_lifetime_hours', 3))

# Créer le dossier d'upload s'il n'existe pas
# os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True) # Non utilisé dans le code actuel, mais bonne pratique

db = SQLAlchemy(app)

# ==================== MODÈLES DE BASE DE DONNÉES ====================

# Les modèles de données (User, Patient, ConsultationPrenatale, SuiviVIH, SuiviTuberculose, SuiviSanteMentale, Message)
# sont conservés tels qu'initialisés dans le code fourni par l'utilisateur,
# y compris les modifications comme 'ondelete='CASCADE'' et 'lazy='dynamic''.

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    telephone = db.Column(db.String(20))
    mot_de_passe = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), nullable=False, index=True)
    zone = db.Column(db.String(50))
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    actif = db.Column(db.Boolean, default=True)

    def __repr__(self):
        return f'<User {self.prenom} {self.nom}>'

class Patient(db.Model):
    __tablename__ = 'patients'
    id = db.Column(db.Integer, primary_key=True)
    numero_dossier = db.Column(db.String(20), unique=True, nullable=False, index=True)
    nom = db.Column(db.String(100), nullable=False, index=True)
    prenom = db.Column(db.String(100), nullable=False)
    date_naissance = db.Column(db.Date, nullable=False)
    sexe = db.Column(db.String(1), nullable=False)
    telephone = db.Column(db.String(20))
    adresse = db.Column(db.Text)
    zone = db.Column(db.String(50), index=True)
    contact_urgence = db.Column(db.String(100))
    telephone_urgence = db.Column(db.String(20))
    date_enregistrement = db.Column(db.DateTime, default=datetime.utcnow)
    actif = db.Column(db.Boolean, default=True)

    def __repr__(self):
        return f'<Patient {self.numero_dossier} - {self.prenom} {self.nom}>'

    def age(self):
        """Calculer l'âge du patient"""
        today = datetime.now().date()
        return today.year - self.date_naissance.year - ((today.month, today.day) < (self.date_naissance.month, self.date_naissance.day))

class ConsultationPrenatale(db.Model):
    __tablename__ = 'consultations_prenatales'
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id', ondelete='CASCADE'), nullable=False, index=True)
    type_cpn = db.Column(db.String(10), nullable=False)
    date_consultation = db.Column(db.Date, nullable=False, index=True)
    age_gestationnel = db.Column(db.Integer)
    poids = db.Column(db.Float)
    tension_arterielle = db.Column(db.String(20))
    hemoglobine = db.Column(db.Float)
    date_prevue_accouchement = db.Column(db.Date)
    observations = db.Column(db.Text)
    medecin_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'))
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    
    patient = db.relationship('Patient', backref=db.backref('consultations_prenatales', lazy='dynamic', cascade='all, delete-orphan'))
    medecin = db.relationship('User', backref='consultations_effectuees')

    def __repr__(self):
        return f'<CPN {self.type_cpn} - Patient {self.patient_id}>'

class SuiviVIH(db.Model):
    __tablename__ = 'suivi_vih'
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id', ondelete='CASCADE'), nullable=False, index=True)
    date_depistage = db.Column(db.Date, nullable=False)
    statut = db.Column(db.String(20), nullable=False)
    date_debut_traitement = db.Column(db.Date)
    regime_arv = db.Column(db.String(100))
    charge_virale = db.Column(db.String(50))
    cd4 = db.Column(db.Integer)
    observance = db.Column(db.String(50))
    prochain_rdv = db.Column(db.Date, index=True)
    notes = db.Column(db.Text)
    agent_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'))
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    
    patient = db.relationship('Patient', backref=db.backref('suivi_vih', lazy='dynamic', cascade='all, delete-orphan'))
    agent = db.relationship('User', backref='suivis_vih')

    def __repr__(self):
        return f'<SuiviVIH {self.statut} - Patient {self.patient_id}>'

class SuiviTuberculose(db.Model):
    __tablename__ = 'suivi_tuberculose'
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id', ondelete='CASCADE'), nullable=False, index=True)
    date_diagnostic = db.Column(db.Date, nullable=False)
    type_tb = db.Column(db.String(50))
    date_debut_traitement = db.Column(db.Date)
    phase_traitement = db.Column(db.String(50))
    bacilloscopie = db.Column(db.String(20))
    radiographie = db.Column(db.String(100))
    observance = db.Column(db.String(50))
    prochain_rdv = db.Column(db.Date, index=True)
    notes = db.Column(db.Text)
    medecin_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'))
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    
    patient = db.relationship('Patient', backref=db.backref('suivi_tuberculose', lazy='dynamic', cascade='all, delete-orphan'))
    medecin = db.relationship('User', backref='suivis_tb')

    def __repr__(self):
        return f'<SuiviTB {self.type_tb} - Patient {self.patient_id}>'

class SuiviSanteMentale(db.Model):
    __tablename__ = 'suivi_sante_mentale'
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id', ondelete='CASCADE'), nullable=False, index=True)
    date_consultation = db.Column(db.Date, nullable=False)
    motif = db.Column(db.String(200))
    diagnostic = db.Column(db.String(200))
    traitement = db.Column(db.Text)
    evolution = db.Column(db.Text)
    prochain_rdv = db.Column(db.Date, index=True)
    psychologue_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'))
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    
    patient = db.relationship('Patient', backref=db.backref('suivi_sante_mentale', lazy='dynamic', cascade='all, delete-orphan'))
    psychologue = db.relationship('User', backref='consultations_psy')

    def __repr__(self):
        return f'<SuiviPsy - Patient {self.patient_id}>'

class Message(db.Model):
    __tablename__ = 'messages'
    id = db.Column(db.Integer, primary_key=True)
    expediteur_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    destinataire_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    sujet = db.Column(db.String(200), nullable=False)
    contenu = db.Column(db.Text, nullable=False)
    lu = db.Column(db.Boolean, default=False, index=True)
    date_envoi = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    expediteur = db.relationship('User', foreign_keys=[expediteur_id], backref='messages_envoyes')
    destinataire = db.relationship('User', foreign_keys=[destinataire_id], backref='messages_recus')

    def __repr__(self):
        return f'<Message {self.sujet}>'

# ==================== DÉCORATEURS ====================

def login_required(f):
    """Décorateur pour protéger les routes"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Veuillez vous connecter pour accéder à cette page.', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

def role_required(*roles):
    """Décorateur pour vérifier les rôles"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                flash('Veuillez vous connecter.', 'warning')
                return redirect(url_for('login'))
            
            user = User.query.get(session['user_id'])
            if not user or user.role not in roles:
                flash('Vous n\'avez pas les permissions nécessaires.', 'danger')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# ==================== FILTRES JINJA ====================

@app.template_filter('format_date')
def format_date(date_obj, format='%d/%m/%Y'):
    """Formater une date"""
    if date_obj:
        return date_obj.strftime(format)
    return ''

@app.template_filter('format_datetime')
def format_datetime(datetime_obj):
    """Formater une date et heure"""
    if datetime_obj:
        return datetime_obj.strftime('%d/%m/%Y à %H:%M')
    return ''

@app.context_processor
def utility_processor():
    """Injecter des fonctions utilitaires dans les templates"""
    def now():
        return datetime.now()
    return dict(now=now, app_config=app_config)

# ==================== ROUTES PUBLIQUES ====================

@app.route('/')
def index():
    """Page d'accueil publique"""
    try:
        stats = {
            'patients': Patient.query.filter_by(actif=True).count(),
            'membres': User.query.filter_by(actif=True).count(),
            'cpn_mois': ConsultationPrenatale.query.filter(
                ConsultationPrenatale.date_creation >= datetime.now() - timedelta(days=30)
            ).count()
        }
    except Exception as e:
        print(f"Erreur lors du chargement des statistiques: {e}")
        stats = {'patients': 0, 'membres': 0, 'cpn_mois': 0}
    
    return render_template('index.html', stats=stats)

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Page de connexion"""
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        
        if not email or not password:
            flash('Veuillez remplir tous les champs.', 'warning')
            return render_template('login.html')
        
        try:
            user = User.query.filter_by(email=email, actif=True).first()
            
            if user and check_password_hash(user.mot_de_passe, password):
                session.permanent = True
                session['user_id'] = user.id
                session['user_name'] = f"{user.prenom} {user.nom}"
                session['user_role'] = user.role
                
                flash(f'Bienvenue {user.prenom} !', 'success')
                
                # Redirection vers la page demandée ou dashboard
                next_page = request.args.get('next')
                return redirect(next_page if next_page else url_for('dashboard'))
            else:
                flash('Email ou mot de passe incorrect.', 'danger')
        except Exception as e:
            print(f"Erreur lors de la connexion: {e}")
            flash('Une erreur est survenue. Veuillez réessayer.', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    """Déconnexion"""
    session.clear()
    flash('Vous êtes déconnecté.', 'info')
    return redirect(url_for('index'))

# ==================== DASHBOARD ====================

@app.route('/dashboard')
@login_required
def dashboard():
    """Tableau de bord principal"""
    try:
        user = User.query.get(session['user_id'])
        
        if not user:
            flash('Session expirée. Veuillez vous reconnecter.', 'warning')
            return redirect(url_for('logout'))
        
        # Statistiques
        stats = {
            'total_patients': Patient.query.filter_by(actif=True).count(),
            'cpn_ce_mois': ConsultationPrenatale.query.filter(
                ConsultationPrenatale.date_creation >= datetime.now().replace(day=1)
            ).count(),
            'vih_actifs': SuiviVIH.query.filter_by(statut='positif').count(),
            'tb_actifs': SuiviTuberculose.query.count(),
            'consultations_psy': SuiviSanteMentale.query.filter(
                SuiviSanteMentale.date_creation >= datetime.now().replace(day=1)
            ).count(),
            'messages_non_lus': Message.query.filter_by(
                destinataire_id=user.id, lu=False
            ).count()
        }
        
        # Rendez-vous proches (si médecin ou sage-femme)
        rdv_proches = []
        if user.role in ['medecin', 'sage_femme']:
            rdv_proches = ConsultationPrenatale.query.filter(
                ConsultationPrenatale.date_prevue_accouchement >= datetime.now().date(),
                ConsultationPrenatale.date_prevue_accouchement <= datetime.now().date() + timedelta(days=30)
            ).order_by(ConsultationPrenatale.date_prevue_accouchement).limit(5).all()
        
        return render_template('dashboard.html', user=user, stats=stats, rdv_proches=rdv_proches)
    
    except Exception as e:
        print(f"Erreur dashboard: {e}")
        flash('Erreur lors du chargement du tableau de bord.', 'danger')
        return redirect(url_for('index'))

# ==================== GESTION DES PATIENTS ====================

@app.route('/patients')
@login_required
def liste_patients():
    """Liste des patients avec pagination et recherche"""
    try:
        page = request.args.get('page', 1, type=int)
        search = request.args.get('search', '').strip()
        zone = request.args.get('zone', '')
        
        query = Patient.query.filter_by(actif=True)
        
        # Filtres
        if search:
            query = query.filter(
                db.or_(
                    Patient.nom.like(f'%{search}%'),
                    Patient.prenom.like(f'%{search}%'),
                    Patient.numero_dossier.like(f'%{search}%')
                )
            )
        
        if zone and zone != 'all':
            query = query.filter_by(zone=zone)
        
        per_page = app_config.get('pagination', {}).get('items_per_page', 20)
        patients = query.order_by(Patient.date_enregistrement.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        
        return render_template('patients/liste.html', patients=patients, search=search, zone=zone, zones=app_config.get('zones', []))
    
    except Exception as e:
        print(f"Erreur liste patients: {e}")
        flash('Erreur lors du chargement de la liste.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/patients/nouveau', methods=['GET', 'POST'])
@login_required
def nouveau_patient():
    """Enregistrer un nouveau patient"""
    if request.method == 'POST':
        try:
            # Validation des champs obligatoires
            required_fields = ['nom', 'prenom', 'date_naissance', 'sexe', 'zone']
            for field in required_fields:
                if not request.form.get(field):
                    flash(f'Le champ **{field.replace("_", " ").capitalize()}** est obligatoire.', 'warning')
                    return render_template('patients/nouveau.html', zones=app_config.get('zones', []), form=request.form)
            
            # Générer le numéro de dossier
            dernier_patient = Patient.query.order_by(Patient.id.desc()).first()
            numero = f"ADJ{str(dernier_patient.id + 1 if dernier_patient else 1).zfill(6)}"
            
            # Créer le patient
            patient = Patient(
                numero_dossier=numero,
                nom=request.form.get('nom').upper().strip(),
                prenom=request.form.get('prenom').strip(),
                date_naissance=datetime.strptime(request.form.get('date_naissance'), '%Y-%m-%d').date(),
                sexe=request.form.get('sexe'),
                telephone=request.form.get('telephone', '').strip(),
                adresse=request.form.get('adresse', '').strip(),
                zone=request.form.get('zone'),
                contact_urgence=request.form.get('contact_urgence', '').strip(),
                telephone_urgence=request.form.get('telephone_urgence', '').strip()
            )
            
            db.session.add(patient)
            db.session.commit()
            
            flash(f'Patient **{patient.prenom} {patient.nom}** enregistré avec succès ! Son numéro de dossier est **{numero}**.', 'success')
            return redirect(url_for('fiche_patient', patient_id=patient.id))
        
        except ValueError as e:
            db.session.rollback()
            flash('Date(s) invalide(s). Veuillez vérifier le format.', 'danger')
        except Exception as e:
            db.session.rollback()
            print(f"Erreur création patient: {e}")
            flash('Erreur lors de l\'enregistrement du patient. Vérifiez les données.', 'danger')
    
    return render_template('patients/nouveau.html', zones=app_config.get('zones', []), form={})

@app.route('/patients/<int:patient_id>')
@login_required
def fiche_patient(patient_id):
    """Fiche détaillée d'un patient"""
    try:
        patient = Patient.query.get_or_404(patient_id)
        
        # Charger les historiques de suivi
        historique_cpn = patient.consultations_prenatales.order_by(ConsultationPrenatale.date_consultation.desc()).all()
        historique_vih = patient.suivi_vih.order_by(SuiviVIH.date_depistage.desc()).all()
        historique_tb = patient.suivi_tuberculose.order_by(SuiviTuberculose.date_diagnostic.desc()).all()
        historique_psy = patient.suivi_sante_mentale.order_by(SuiviSanteMentale.date_consultation.desc()).all()
        
        return render_template('patients/fiche.html', 
                               patient=patient,
                               historique_cpn=historique_cpn,
                               historique_vih=historique_vih,
                               historique_tb=historique_tb,
                               historique_psy=historique_psy)
    except Exception as e:
        print(f"Erreur fiche patient: {e}")
        flash('Patient introuvable.', 'danger')
        return redirect(url_for('liste_patients'))

# ==================== CONSULTATIONS PRÉNATALES ====================

@app.route('/cpn')
@login_required
@role_required('medecin', 'sage_femme', 'admin')
def liste_cpn():
    """Liste des consultations prénatales"""
    try:
        page = request.args.get('page', 1, type=int)
        per_page = app_config.get('pagination', {}).get('items_per_page', 20)
        
        cpn_list = ConsultationPrenatale.query.order_by(
            ConsultationPrenatale.date_consultation.desc()
        ).paginate(page=page, per_page=per_page, error_out=False)
        
        return render_template('cpn/liste.html', consultations=cpn_list)
    except Exception as e:
        print(f"Erreur liste CPN: {e}")
        flash('Erreur lors du chargement des consultations.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/cpn/nouvelle/<int:patient_id>', methods=['GET', 'POST'])
@login_required
@role_required('medecin', 'sage_femme')
def nouvelle_cpn(patient_id):
    """Nouvelle consultation prénatale"""
    try:
        patient = Patient.query.get_or_404(patient_id)
        
        if patient.sexe != 'F':
            flash('Les consultations prénatales sont réservées aux patientes (sexe F).', 'warning')
            return redirect(url_for('fiche_patient', patient_id=patient_id))
        
        if request.method == 'POST':
            # Validation des champs obligatoires
            required_cpn = ['type_cpn', 'date_consultation']
            for field in required_cpn:
                if not request.form.get(field):
                    flash(f'Le champ **{field.replace("_", " ").capitalize()}** est obligatoire.', 'warning')
                    return render_template('cpn/nouvelle.html', patient=patient, cpn_types=app_config.get('cpn_types', []), form=request.form)

            cpn = ConsultationPrenatale(
                patient_id=patient_id,
                type_cpn=request.form.get('type_cpn'),
                date_consultation=datetime.strptime(request.form.get('date_consultation'), '%Y-%m-%d').date(),
                age_gestationnel=request.form.get('age_gestationnel', type=int) if request.form.get('age_gestationnel') else None,
                poids=request.form.get('poids', type=float) if request.form.get('poids') else None,
                tension_arterielle=request.form.get('tension', '').strip(),
                hemoglobine=request.form.get('hemoglobine', type=float) if request.form.get('hemoglobine') else None,
                date_prevue_accouchement=datetime.strptime(request.form.get('date_prevue'), '%Y-%m-%d').date() if request.form.get('date_prevue') else None,
                observations=request.form.get('observations', '').strip(),
                medecin_id=session['user_id']
            )
            
            db.session.add(cpn)
            db.session.commit()
            
            flash('Consultation prénatale enregistrée avec succès !', 'success')
            return redirect(url_for('fiche_patient', patient_id=patient_id))
        
        return render_template('cpn/nouvelle.html', patient=patient, cpn_types=app_config.get('cpn_types', []), form={})
    
    except ValueError:
        flash('Date ou valeur numérique invalide.', 'danger')
        return redirect(url_for('fiche_patient', patient_id=patient_id))
    except Exception as e:
        db.session.rollback()
        print(f"Erreur nouvelle CPN: {e}")
        flash('Erreur lors de l\'enregistrement de la consultation.', 'danger')
        return redirect(url_for('fiche_patient', patient_id=patient_id))

# ==================== SUIVI VIH ====================

@app.route('/vih')
@login_required
def liste_vih():
    """Liste des suivis VIH (statut positif)"""
    try:
        suivis = SuiviVIH.query.filter_by(statut='positif').order_by(
            SuiviVIH.prochain_rdv
        ).all()
        return render_template('vih/liste.html', suivis=suivis)
    except Exception as e:
        print(f"Erreur liste VIH: {e}")
        flash('Erreur lors du chargement des suivis VIH.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/vih/nouveau/<int:patient_id>', methods=['GET', 'POST'])
@login_required
def nouveau_suivi_vih(patient_id):
    """Nouveau suivi VIH"""
    try:
        patient = Patient.query.get_or_404(patient_id)
        
        if request.method == 'POST':
            required_vih = ['date_depistage', 'statut']
            for field in required_vih:
                if not request.form.get(field):
                    flash(f'Le champ **{field.replace("_", " ").capitalize()}** est obligatoire.', 'warning')
                    return render_template('vih/nouveau.html', patient=patient, arv_regimens=app_config.get('arv_regimens', []), form=request.form)

            suivi = SuiviVIH(
                patient_id=patient_id,
                date_depistage=datetime.strptime(request.form.get('date_depistage'), '%Y-%m-%d').date(),
                statut=request.form.get('statut'),
                date_debut_traitement=datetime.strptime(request.form.get('date_debut_traitement'), '%Y-%m-%d').date() if request.form.get('date_debut_traitement') else None,
                regime_arv=request.form.get('regime_arv', '').strip(),
                charge_virale=request.form.get('charge_virale', '').strip(),
                cd4=request.form.get('cd4', type=int) if request.form.get('cd4') else None,
                observance=request.form.get('observance'),
                prochain_rdv=datetime.strptime(request.form.get('prochain_rdv'), '%Y-%m-%d').date() if request.form.get('prochain_rdv') else None,
                notes=request.form.get('notes', '').strip(),
                agent_id=session['user_id']
            )
            
            db.session.add(suivi)
            db.session.commit()
            
            flash('Suivi VIH enregistré avec succès !', 'success')
            return redirect(url_for('fiche_patient', patient_id=patient_id))
        
        return render_template('vih/nouveau.html', patient=patient, arv_regimens=app_config.get('arv_regimens', []), form={})
    
    except ValueError:
        flash('Date ou valeur numérique invalide.', 'danger')
        return redirect(url_for('fiche_patient', patient_id=patient_id))
    except Exception as e:
        db.session.rollback()
        print(f"Erreur nouveau suivi VIH: {e}")
        flash('Erreur lors de l\'enregistrement du suivi.', 'danger')
        return redirect(url_for('fiche_patient', patient_id=patient_id))

# ==================== SUIVI TUBERCULOSE ====================

@app.route('/tb')
@login_required
def liste_tb():
    """Liste des suivis Tuberculose"""
    try:
        suivis = SuiviTuberculose.query.order_by(
            SuiviTuberculose.prochain_rdv
        ).all()
        return render_template('tb/liste.html', suivis=suivis)
    except Exception as e:
        print(f"Erreur liste TB: {e}")
        flash('Erreur lors du chargement des suivis Tuberculose.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/tb/nouveau/<int:patient_id>', methods=['GET', 'POST'])
@login_required
@role_required('medecin', 'admin')
def nouveau_suivi_tb(patient_id):
    """Nouveau suivi Tuberculose"""
    try:
        patient = Patient.query.get_or_404(patient_id)
        
        if request.method == 'POST':
            required_tb = ['date_diagnostic']
            for field in required_tb:
                if not request.form.get(field):
                    flash(f'Le champ **{field.replace("_", " ").capitalize()}** est obligatoire.', 'warning')
                    return render_template('tb/nouveau.html', patient=patient, form=request.form)

            suivi = SuiviTuberculose(
                patient_id=patient_id,
                date_diagnostic=datetime.strptime(request.form.get('date_diagnostic'), '%Y-%m-%d').date(),
                type_tb=request.form.get('type_tb', '').strip(),
                date_debut_traitement=datetime.strptime(request.form.get('date_debut_traitement'), '%Y-%m-%d').date() if request.form.get('date_debut_traitement') else None,
                phase_traitement=request.form.get('phase_traitement'),
                bacilloscopie=request.form.get('bacilloscopie', '').strip(),
                radiographie=request.form.get('radiographie', '').strip(),
                observance=request.form.get('observance'),
                prochain_rdv=datetime.strptime(request.form.get('prochain_rdv'), '%Y-%m-%d').date() if request.form.get('prochain_rdv') else None,
                notes=request.form.get('notes', '').strip(),
                medecin_id=session['user_id']
            )
            
            db.session.add(suivi)
            db.session.commit()
            
            flash('Suivi Tuberculose enregistré avec succès !', 'success')
            return redirect(url_for('fiche_patient', patient_id=patient_id))
        
        return render_template('tb/nouveau.html', patient=patient, form={})
    
    except ValueError:
        flash('Date ou valeur numérique invalide.', 'danger')
        return redirect(url_for('fiche_patient', patient_id=patient_id))
    except Exception as e:
        db.session.rollback()
        print(f"Erreur nouveau suivi TB: {e}")
        flash('Erreur lors de l\'enregistrement du suivi.', 'danger')
        return redirect(url_for('fiche_patient', patient_id=patient_id))

# ==================== SUIVI SANTÉ MENTALE ====================

@app.route('/psy/nouveau/<int:patient_id>', methods=['GET', 'POST'])
@login_required
@role_required('psychologue', 'admin')
def nouveau_suivi_psy(patient_id):
    """Nouvelle consultation en santé mentale"""
    try:
        patient = Patient.query.get_or_404(patient_id)
        
        if request.method == 'POST':
            required_psy = ['date_consultation', 'motif']
            for field in required_psy:
                if not request.form.get(field):
                    flash(f'Le champ **{field.replace("_", " ").capitalize()}** est obligatoire.', 'warning')
                    return render_template('psy/nouveau.html', patient=patient, form=request.form)

            suivi = SuiviSanteMentale(
                patient_id=patient_id,
                date_consultation=datetime.strptime(request.form.get('date_consultation'), '%Y-%m-%d').date(),
                motif=request.form.get('motif', '').strip(),
                diagnostic=request.form.get('diagnostic', '').strip(),
                traitement=request.form.get('traitement', '').strip(),
                evolution=request.form.get('evolution', '').strip(),
                prochain_rdv=datetime.strptime(request.form.get('prochain_rdv'), '%Y-%m-%d').date() if request.form.get('prochain_rdv') else None,
                psychologue_id=session['user_id']
            )
            
            db.session.add(suivi)
            db.session.commit()
            
            flash('Consultation psychologique enregistrée avec succès !', 'success')
            return redirect(url_for('fiche_patient', patient_id=patient_id))
        
        return render_template('psy/nouveau.html', patient=patient, form={})
    
    except ValueError:
        flash('Date invalide.', 'danger')
        return redirect(url_for('fiche_patient', patient_id=patient_id))
    except Exception as e:
        db.session.rollback()
        print(f"Erreur nouveau suivi Psy: {e}")
        flash('Erreur lors de l\'enregistrement de la consultation.', 'danger')
        return redirect(url_for('fiche_patient', patient_id=patient_id))

# ==================== MESSAGERIE ====================

@app.route('/messages')
@login_required
def messagerie():
    """Boîte de réception et messages envoyés"""
    try:
        messages_recus = Message.query.filter_by(
            destinataire_id=session['user_id']
        ).order_by(Message.date_envoi.desc()).all()
        
        messages_envoyes = Message.query.filter_by(
            expediteur_id=session['user_id']
        ).order_by(Message.date_envoi.desc()).all()
        
        return render_template('messagerie/index.html', 
                             messages_recus=messages_recus,
                             messages_envoyes=messages_envoyes)
    except Exception as e:
        print(f"Erreur messagerie: {e}")
        flash('Erreur lors du chargement des messages.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/messages/nouveau', methods=['GET', 'POST'])
@login_required
def nouveau_message():
    """Nouveau message"""
    try:
        if request.method == 'POST':
            destinataire_id = request.form.get('destinataire_id', type=int)
            sujet = request.form.get('sujet', '').strip()
            contenu = request.form.get('contenu', '').strip()
            
            if not destinataire_id or destinataire_id == session['user_id']:
                flash('Destinataire invalide.', 'warning')
                return redirect(url_for('nouveau_message'))
            
            if not sujet or not contenu:
                flash('Le sujet et le contenu du message sont obligatoires.', 'warning')
                return redirect(url_for('nouveau_message'))
            
            message = Message(
                expediteur_id=session['user_id'],
                destinataire_id=destinataire_id,
                sujet=sujet,
                contenu=contenu
            )
            
            db.session.add(message)
            db.session.commit()
            
            flash('Message envoyé avec succès !', 'success')
            return redirect(url_for('messagerie'))
        
        utilisateurs = User.query.filter(
            User.id != session['user_id'], 
            User.actif == True
        ).order_by(User.role, User.nom).all()
        
        return render_template('messagerie/nouveau.html', utilisateurs=utilisateurs)
    except Exception as e:
        db.session.rollback()
        print(f"Erreur envoi message: {e}")
        flash('Erreur lors de l\'envoi du message.', 'danger')
        return redirect(url_for('messagerie'))

@app.route('/messages/<int:message_id>')
@login_required
def lire_message(message_id):
    """Afficher un message et le marquer comme lu"""
    try:
        message = Message.query.get_or_404(message_id)
        
        # S'assurer que l'utilisateur est le destinataire
        if message.destinataire_id != session['user_id'] and message.expediteur_id != session['user_id']:
            flash('Vous n\'avez pas la permission de lire ce message.', 'danger')
            return redirect(url_for('messagerie'))
        
        # Marquer comme lu si c'est le destinataire
        if message.destinataire_id == session['user_id'] and not message.lu:
            message.lu = True
            db.session.commit()
            
        return render_template('messagerie/message.html', message=message)
        
    except Exception as e:
        print(f"Erreur lecture message: {e}")
        flash('Message introuvable.', 'danger')
        return redirect(url_for('messagerie'))

# ==================== ADMINISTRATION ====================

@app.route('/admin/utilisateurs')
@login_required
@role_required('admin')
def admin_utilisateurs():
    """Gestion des utilisateurs (affichage)"""
    try:
        utilisateurs = User.query.order_by(User.role, User.nom).all()
        return render_template('admin/utilisateurs.html', utilisateurs=utilisateurs, roles=app_config.get('roles', ['admin', 'medecin', 'sage_femme', 'agent', 'psychologue']))
    except Exception as e:
        print(f"Erreur gestion utilisateurs: {e}")
        flash('Erreur lors du chargement des utilisateurs.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/admin/utilisateurs/ajouter', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def ajouter_utilisateur():
    """Ajouter un nouvel utilisateur"""
    if request.method == 'POST':
        try:
            email = request.form.get('email', '').strip().lower()
            mot_de_passe = request.form.get('mot_de_passe', '')
            role = request.form.get('role', '')
            
            if User.query.filter_by(email=email).first():
                flash('Un utilisateur avec cet email existe déjà.', 'warning')
                return redirect(url_for('ajouter_utilisateur'))
            
            if not mot_de_passe or len(mot_de_passe) < 6:
                flash('Le mot de passe doit contenir au moins 6 caractères.', 'warning')
                return redirect(url_for('ajouter_utilisateur'))
            
            user = User(
                nom=request.form.get('nom').upper().strip(),
                prenom=request.form.get('prenom').strip(),
                email=email,
                telephone=request.form.get('telephone', '').strip(),
                mot_de_passe=generate_password_hash(mot_de_passe),
                role=role,
                zone=request.form.get('zone', '').strip()
            )
            db.session.add(user)
            db.session.commit()
            flash(f'Utilisateur **{user.prenom} {user.nom}** créé avec succès !', 'success')
            return redirect(url_for('admin_utilisateurs'))
            
        except Exception as e:
            db.session.rollback()
            print(f"Erreur ajout utilisateur: {e}")
            flash('Erreur lors de l\'ajout de l\'utilisateur.', 'danger')
    
    return render_template('admin/ajouter_utilisateur.html', 
                           roles=app_config.get('roles', ['admin', 'medecin', 'sage_femme', 'agent', 'psychologue']),
                           zones=app_config.get('zones', []))

# Ajout d'une route pour la modification/désactivation (non implémentée entièrement mais route créée)
@app.route('/admin/utilisateurs/modifier/<int:user_id>', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def modifier_utilisateur(user_id):
    """Modifier un utilisateur existant (à implémenter)"""
    user = User.query.get_or_404(user_id)
    # L'implémentation du formulaire et de la logique de mise à jour serait ici.
    flash('Fonction de modification d\'utilisateur non implémentée.', 'info')
    return redirect(url_for('admin_utilisateurs'))


@app.route('/admin/rapports')
@login_required
@role_required('admin')
def admin_rapports():
    """Génération de rapports mensuels"""
    try:
        mois_str = request.args.get('mois', datetime.now().strftime('%Y-%m'))
        debut_mois = datetime.strptime(mois_str, '%Y-%m')
        # Calculer le premier jour du mois suivant pour la borne de fin
        fin_mois = (debut_mois.replace(day=28) + timedelta(days=4)).replace(day=1)
        
        rapport = {
            'cpn': ConsultationPrenatale.query.filter(
                ConsultationPrenatale.date_creation >= debut_mois,
                ConsultationPrenatale.date_creation < fin_mois
            ).count(),
            'vih': SuiviVIH.query.filter(
                SuiviVIH.date_creation >= debut_mois,
                SuiviVIH.date_creation < fin_mois
            ).count(),
            'tb': SuiviTuberculose.query.filter(
                SuiviTuberculose.date_creation >= debut_mois,
                SuiviTuberculose.date_creation < fin_mois
            ).count(),
            'psy': SuiviSanteMentale.query.filter(
                SuiviSanteMentale.date_creation >= debut_mois,
                SuiviSanteMentale.date_creation < fin_mois
            ).count()
        }
        
        return render_template('admin/rapports.html', rapport=rapport, mois=mois_str)
    except ValueError:
        flash('Format de mois invalide.', 'danger')
        return redirect(url_for('admin_rapports', mois=datetime.now().strftime('%Y-%m')))
    except Exception as e:
        print(f"Erreur rapports: {e}")
        flash('Erreur lors de la génération du rapport.', 'danger')
        return redirect(url_for('dashboard'))

# ==================== API ====================

@app.route('/api/stats')
@login_required
def api_stats():
    """Endpoint API pour les statistiques de base"""
    try:
        # Simplifié pour inclure toutes les statistiques principales
        return jsonify({
            'patients': Patient.query.filter_by(actif=True).count(),
            'cpn_mois': ConsultationPrenatale.query.filter(
                ConsultationPrenatale.date_creation >= datetime.now().replace(day=1)
            ).count(),
            'vih_positif': SuiviVIH.query.filter_by(statut='positif').count(),
            'tb_total': SuiviTuberculose.query.count()
        })
    except Exception as e:
        print(f"Erreur API stats: {e}")
        return jsonify({'error': 'Erreur lors de la récupération des statistiques'}), 500

# ==================== INITIALISATION ====================

@app.cli.command()
def init_db():
    """Initialiser la base de données"""
    try:
        print("Tentative d'initialisation de la base de données...")
        db.create_all()
        print("Base de données initialisée avec succès !")
    except Exception as e:
        print(f"Erreur lors de l'initialisation de la DB: {e}")
        print("Veuillez vérifier votre configuration de connexion à la base de données (SQLALCHEMY_DATABASE_URI).")

@app.cli.command()
def create_admin():
    """Créer un compte administrateur"""
    try:
        # Vérifier si un admin existe déjà
        if User.query.filter_by(email='admin@adjahi.org').first():
            print("Le compte administrateur par défaut existe déjà.")
            return

        admin = User(
            nom='Admin',
            prenom='ONG ADJAHI',
            email='admin@adjahi.org',
            telephone='0000000000',
            mot_de_passe=generate_password_hash('admin123'),
            role='admin',
            zone='Grand-Bassam'
        )
        db.session.add(admin)
        db.session.commit()
        print("Compte administrateur créé : **admin@adjahi.org** / **admin123**")
    except Exception as e:
        db.session.rollback()
        print(f"Erreur lors de la création de l'administrateur: {e}")
        print("Assurez-vous que la base de données est initialisée.")
# ==================== COMMANDES CLI FLASK PERSONNALISÉES ====================

# Importation spécifique pour les commandes CLI et le hachage
import click 

# --- Fonction utilitaire pour lire le fichier de données initiales
def load_initial_data(filename='initial_data.json'):
    """Charge les données initiales (utilisateurs, patients) à partir d'un fichier JSON."""
    try:
        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Erreur: Le fichier de données initiales '{filename}' est introuvable.")
        return None
    except Exception as e:
        print(f"Erreur lors du chargement des données initiales: {e}")
        return None

@app.cli.command('init-db')
@click.option('--drop-all', is_flag=True, help='Supprime et recrée toutes les tables.')
def init_db_command(drop_all):
    """Initialise la base de données et insère les utilisateurs/patients de base."""
    if drop_all:
        click.echo('⚠️ Suppression de toutes les tables existantes...')
        db.drop_all()

    click.echo('⚙️ Création des tables de la base de données...')
    db.create_all()

    data = load_initial_data()
    if not data:
        return

    # --- 1. Insertion des Utilisateurs
    initial_users = data.get('initial_users', [])
    if initial_users:
        click.echo(f'👤 Insertion de {len(initial_users)} utilisateurs initiaux...')
        for user_data in initial_users:
            if User.query.filter_by(email=user_data['email']).first():
                click.echo(f"   -> L'utilisateur {user_data['email']} existe déjà. Saut.")
                continue

            hashed_password = generate_password_hash(user_data['mot_de_passe_clair'])
            
            new_user = User(
                nom=user_data['nom'],
                prenom=user_data['prenom'],
                email=user_data['email'],
                telephone=user_data.get('telephone'),
                mot_de_passe=hashed_password,
                role=user_data['role'],
                zone=user_data.get('zone'),
                actif=user_data.get('actif', True)
            )
            db.session.add(new_user)
        
        try:
            db.session.commit()
            click.echo('✅ Utilisateurs insérés avec succès.')
        except Exception as e:
            db.session.rollback()
            click.echo(f"❌ Erreur lors de l'insertion des utilisateurs: {e}")
            return


    # --- 2. Insertion des Patients
    initial_patients = data.get('initial_patients', [])
    if initial_patients:
        click.echo(f'🧑‍⚕️ Insertion de {len(initial_patients)} patients initiaux...')
        for patient_data in initial_patients:
            if Patient.query.filter_by(numero_dossier=patient_data['numero_dossier']).first():
                click.echo(f"   -> Le patient {patient_data['numero_dossier']} existe déjà. Saut.")
                continue

            try:
                new_patient = Patient(
                    numero_dossier=patient_data['numero_dossier'],
                    nom=patient_data['nom'],
                    prenom=patient_data['prenom'],
                    date_naissance=datetime.strptime(patient_data['date_naissance'], '%Y-%m-%d').date(),
                    sexe=patient_data['sexe'],
                    telephone=patient_data.get('telephone'),
                    adresse=patient_data.get('adresse'),
                    zone=patient_data.get('zone'),
                    contact_urgence=patient_data.get('contact_urgence'),
                    telephone_urgence=patient_data.get('telephone_urgence'),
                    actif=patient_data.get('actif', True)
                )
                db.session.add(new_patient)
            except ValueError as ve:
                click.echo(f"   -> Erreur de format de date pour le patient {patient_data['numero_dossier']}: {ve}. Saut.")
                continue

        try:
            db.session.commit()
            click.echo('✅ Patients insérés avec succès.')
        except Exception as e:
            db.session.rollback()
            click.echo(f"❌ Erreur lors de l'insertion des patients: {e}")
            return

    click.echo('🎉 Initialisation de la base de données terminée.')

# ============================================================================
if __name__ == '__main__':
    # Le code ci-dessous dans __main__ n'est pas nécessaire si l'on utilise 'flask run'
    # mais est conservé pour la compatibilité avec un lancement direct du fichier
    app.run(debug=True, host='0.0.0.0', port=5000)