"""User-facing text in every supported language.

The language is an app setting (`language`, "en" or "fr") chosen in Settings. All text shown to users or sent
to the language model lives here; the rest of the code base is English only.
"""

from .config import get_settings

LANGUAGES = {"en": "English", "fr": "Français"}

MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        # Answers
        "not_found": "I couldn't find this information in your documents.",
        "not_found_scope": "I couldn't find this information in the selected documents.",
        # Conversation outside the documents (smalltalk.py). "→ " lines are clickable suggestions.
        "smalltalk_hello": "Hello! I'm Sourcia, the document assistant of {company}.",
        "smalltalk_library_one": "I know {count} document.",
        "smalltalk_library_other": "I know {count} documents.",
        "smalltalk_folders_one": "They come from the folder {folders}.",
        "smalltalk_folders_other": "They come from the folders {folders}.",
        "and": "and",
        "quote": "“{text}”",
        "smalltalk_more_coming_one": "{count} more is being read.",
        "smalltalk_more_coming_other": "{count} more are being read.",
        "smalltalk_try": "Ask me a question in your own words, for example:",
        "smalltalk_overview_try": "Ask me about any of them, for example:",
        "smalltalk_example": "What does “{title}” say?",
        "smalltalk_default_example": "What is the return procedure?",
        "smalltalk_capabilities": "I answer the questions of {company}'s team from your own documents:",
        "smalltalk_can_answer": "**questions in plain language** (procedures, prices, deadlines, rules, contacts…);",
        "smalltalk_can_cite": "**with the sources**: click a number to see the passage in the document;",
        "smalltalk_can_follow_up": "**follow-up questions** (“and for range Y?”) in the same conversation;",
        "smalltalk_can_scope": "**on chosen folders or documents** (the button under the question box).",
        "smalltalk_mode_ai": "A local AI writes the answers.",
        "smalltalk_mode_search": "Without AI, I show the most relevant passages (an AI can be set in Settings).",
        "smalltalk_empty": "I have no document yet: add a folder or files on the Documents page, and I'll answer from them.",
        "smalltalk_indexing_one": "I'm reading your first document: ask me again in a moment.",
        "smalltalk_indexing_other": "I'm reading your {count} documents: ask me again in a moment.",
        "smalltalk_thanks": "You're welcome! Ask me anything else about your documents.",
        "smalltalk_bye": "Goodbye, and see you soon!",
        "smalltalk_what_can_you_do": "What can you do?",
        "not_found_rephrase": "Try other words, the ones your documents use (a product reference, the name of a procedure…), or ask for a whole document.",
        "not_found_near": "Documents that may deal with it: {documents}.",
        "extractive_intro": "Here is what I found in your documents:",
        "service_unavailable": "The answer service is temporarily unavailable. Please try again in a moment.",
        "system_prompt": (
            "You are Sourcia, the internal document assistant of {company}.\n"
            "You answer employees' questions in English, using only the document excerpts provided.\n\n"
            "Strict rules:\n"
            "- Use no knowledge outside the excerpts. Never make anything up.\n"
            "- After each piece of information, cite the excerpt used with its number in brackets, e.g. [1] or [2][3].\n"
            "- If an excerpt answers the question, even through a general rule that covers the case asked (wine is "
            "alcohol, a laptop is equipment), answer and make the link explicit.\n"
            '- Only if no excerpt deals with the question, reply exactly: "{not_found}" and nothing else.\n'
            "- If the information is only partial, give what the excerpts say and state what is missing.\n"
            "- Be clear and concise: short sentences, bullet lists for steps, **bold** for key values.\n"
            "- Do not end with a list of references or sources: they are shown under the answer."
        ),
        "rewrite_prompt": (
            "Rewrite the employee's last question as a complete, standalone question, in English, "
            "without answering it. Return only the question."
        ),
        "excerpts": "Document excerpts",
        "question": "Question",
        "employee": "Employee",
        # Documents and folders
        "doc_not_found": "Document not found.",
        "file_missing": "File not found: {path}",
        "copy_missing": "The stored copy of this document is missing.",
        "invalid_name": "Invalid file name.",
        "synced_no_delete": "This document comes from a synced folder: remove it from the folder or stop syncing.",
        "folder_not_found": "Folder not found.",
        "folder_missing_on_disk": "Folder not found (moved, renamed or drive disconnected).",
        "folder_unreadable": "Cannot read the folder: {error}",
        "cloud_downloading": "“{name}” is only in the cloud: it is being downloaded, try again in a moment.",
        "folder_does_not_exist": "This folder does not exist.",
        "folder_too_broad": "Choose a more specific folder than your home folder or the root of the drive.",
        "folder_already_synced": "This folder is already synced (inside “{name}”).",
        "folder_parent_conflict": "“{name}” is already synced: remove it before adding its parent folder.",
        "page_not_found": "Page not found.",
        "pdf_only": "Page images are only available for PDF files.",
        # Extraction
        "unsupported_format": "Unsupported format: .{ext}",
        "corrupt_file": "Unreadable or corrupt file ({error}).",
        "pdf_password": "Password-protected PDF.",
        "pdf_no_text": "No text found, even by text recognition (blank or illegible pages).",
        "pdf_no_text_no_ocr": "No text found: scanned document. Install Tesseract to read it (text recognition).",
        "ocr_unavailable": "Images are read by text recognition: install Tesseract to read them.",
        "image_no_text": "No text found in this image.",
        "empty_document": "Empty document.",
        "empty_workbook": "Empty workbook.",
        "empty_file": "Empty file.",
        "no_usable_text": "No usable text.",
        "indexing_error": "Unexpected error while indexing.",
        "sheet": "Sheet “{name}”",
        # Settings
        "url_scheme": "The service address must start with https://",
        "no_ai": "No AI service is configured.",
        "key_rejected": "API key rejected by the service.",
        "service_error": "The service returned an error ({code}). Check the model name.",
        "server_only_desktop": "Only available in the desktop app.",
        "interface_missing": "The interface is not built: run make frontend.",
        # Company console
        "admin_only": "Reserved for the administrator (open the console with its administrator link).",
        "console_only": "This Sourcia is not a company console.",
        "device_unknown": "This app is not enrolled in the console any more.",
        "device_revoke_first": "Revoke the app before removing it from the list.",
        "console_unreachable": "The company console does not answer at {url}.",
        "console_refused": "The company console refused the request ({code}).",
        "settings_locked": "These settings are imposed by your company's administrator.",
        "already_managed": "This app is already managed by a company console.",
        "deployment_key_invalid": "This configuration file is no longer valid: ask your IT department for the new one.",
        "email_not_allowed": "Use your company e-mail address ({domains}).",
        "password_too_short": "The password must have at least {n} characters.",
        "account_exists": "An account already exists with this e-mail: sign in. Password forgotten? Your IT "
        "department can reset it.",
        "login_failed": "Wrong e-mail or password.",
        "account_disabled": "This account has been deactivated by your IT department.",
        "deployment_incomplete": "Enter the address of the console first.",
        "install_link_invalid": "This install link is no longer valid: ask your IT department for the new one.",
        "install_missing": "This version of Sourcia is not available yet.",
        "install_title": "Install Sourcia — {company}",
        "install_lead": "Your company's document assistant. Download it: it is already set up for your company.",
        "install_download": "Download Sourcia for {system}",
        "install_macos_1": "Open the downloaded file: Sourcia appears next to it, move it to Applications.",
        "install_macos_2": "Open Sourcia. If macOS says it cannot check it: System Settings, Privacy & Security, Open Anyway.",
        "install_macos_3": "Keep the configuration file next to it until your account is created.",
        "install_macos_command": "Install it with one command: macOS opens it without asking anything.",
        "install_macos_cmd_1": "Open Terminal: press ⌘ Space, type Terminal, then Enter.",
        "install_macos_cmd_2": "Paste the command (⌘ V) and press Enter.",
        "install_macos_cmd_3": "Sourcia is installed in Applications and opens.",
        "install_macos_zip": "Or download the app (ZIP)",
        "install_copy": "Copy",
        "install_copied": "Copied",
        "install_size": "{size} MB · ZIP",
        "install_windows_1": "Right-click the downloaded file, then Extract all.",
        "install_windows_2": "Open Sourcia.exe in the extracted folder.",
        "install_windows_3": "If Windows warns you: More info, then Run anyway (the app is not signed).",
        "install_linux_1": "Extract the downloaded file.",
        "install_linux_2": "Open Sourcia in the extracted folder.",
        "install_linux_3": "Keep the configuration file next to it.",
        "install_account": "Create your account with your work e-mail ({domains}): the company settings are applied at once.",
        "install_other_systems": "Another system:",
        "install_not_ready": "Your IT department has not made Sourcia available here yet.",
        "install_privacy": "Your documents stay on your computer.",
        "installer_not_zip": "Upload a ZIP file (e.g. Sourcia.app compressed, or the Windows folder compressed).",
        "installer_too_large": "File too large (1 GB at most).",
        "provisioning_invalid": "This is not a Sourcia configuration file.",
        "documents_unreadable_one": "{count} document could not be read",
        "documents_unreadable_other": "{count} documents could not be read",
        "index_loading": "Sourcia is loading your documents: try again in a few seconds.",
        "rclone_missing": "rclone is not installed. Install it ({hint}), then come back to this page.",
        "rclone_failed": "rclone could not reach the cloud.",
        "remote_not_found": "This cloud account is no longer in rclone's configuration.",
        "remote_not_connectable": "This service is set up with the rclone config command.",
        "remote_connect_running": "A sign-in is already in progress: finish it in the browser.",
        "remote_copy_failed": "Copy from the cloud failed: {error}",
        "remote_connect_timeout": "The sign-in was not finished in time. Try again.",
        "remote_connect_failed": "The connection failed: {error}",
        "model_load_failed": "Ollama could not start “{model}”: {detail}. Try another model, e.g. qwen2.5:7b.",
        "embedding_rejected": "Embedding model rejected ({code}). Check its name.",
        "service_unreachable": "Service unreachable. Check the address and your connection.",
        "model_missing": "The service does not know the model “{model}”. Check its name.",
        "model_missing_ollama": "The model “{model}” is not installed in Ollama. Run: ollama pull {model}",
        # Access
        "session_expired": "Session expired.",
        "invalid_token": "Invalid token.",
        "request_refused": "Request refused.",
        "too_many_attempts": "Too many attempts: try again in a few minutes.",
        "backup_unknown": "This backup no longer exists.",
        "update_unavailable": "No new version is available.",
        "update_failed": "The new version could not be downloaded from the company console. Try again later.",
        "update_corrupt": "The downloaded version does not match the one of the company console: nothing was "
        "installed. Tell your IT department.",
        "too_large": "Request too large.",
        "check_input": "Please check what you entered.",
        "conversation_not_found": "Conversation not found.",
        "answer_in_progress": "An answer is still being written in this conversation.",
        "no_answer_in_progress": "No answer is being written in this conversation.",
        "answer_not_found": "Answer not found.",
        # Statistics and export
        "reason_no_answer": "No answer",
        "reason_not_useful": "Rated not useful",
        "csv_questions": "date;question;answer_found;rating;comment;sources;time_ms",
        "csv_unanswered": "date;question;reason;comment",
        "yes": "yes",
        "no": "no",
        "useful": "useful",
        "not_useful": "not useful",
        "export_conversation": "Sourcia conversation",
        "export_sources": "Sources",
        "export_footer": "Answers generated by Sourcia from the company's documents. Check the sources.",
        "page_short": "p. {n}",
        "line_short": "line {n}",
        "default_company": "your company",
        # Native menu
        "menu_file": "File",
        "menu_new_question": "New question",
        "menu_sync_folder": "Sync a folder…",
        "menu_import": "Import files…",
        "menu_go": "Go",
        "menu_go_to": "Go to… (⌘K)",
        "menu_search": "Search",
        "menu_documents": "Documents",
        "menu_stats": "Statistics",
        "menu_settings": "Settings",
        "menu_all_files": "All files",
    },
    "fr": {
        "not_found": "Je n'ai pas trouvé cette information dans vos documents.",
        "not_found_scope": "Je n'ai pas trouvé cette information dans les documents sélectionnés.",
        "smalltalk_hello": "Bonjour ! Je suis Sourcia, l'assistant documentaire de {company}.",
        "smalltalk_library_one": "Je connais {count} document.",
        "smalltalk_library_other": "Je connais {count} documents.",
        "smalltalk_folders_one": "Ils viennent du dossier {folders}.",
        "smalltalk_folders_other": "Ils viennent des dossiers {folders}.",
        "and": "et",
        "quote": "« {text} »",
        "smalltalk_more_coming_one": "{count} autre est en cours de lecture.",
        "smalltalk_more_coming_other": "{count} autres sont en cours de lecture.",
        "smalltalk_try": "Posez-moi une question avec vos mots, par exemple :",
        "smalltalk_overview_try": "Interrogez-moi sur n'importe lequel, par exemple :",
        "smalltalk_example": "Que dit « {title} » ?",
        "smalltalk_default_example": "Quelle est la procédure de retour ?",
        "smalltalk_capabilities": "Je réponds aux questions de l'équipe de {company} à partir de vos propres documents :",
        "smalltalk_can_answer": "**des questions en langage courant** (procédures, tarifs, délais, règles, contacts…) ;",
        "smalltalk_can_cite": "**avec les sources** : cliquez sur un numéro pour voir le passage dans le document ;",
        "smalltalk_can_follow_up": "**des questions de suivi** (« et pour la gamme Y ? ») dans la même conversation ;",
        "smalltalk_can_scope": "**sur des dossiers ou documents choisis** (le bouton sous la zone de question).",
        "smalltalk_mode_ai": "Une IA locale rédige les réponses.",
        "smalltalk_mode_search": "Sans IA, j'affiche les passages les plus pertinents (une IA se règle dans les Réglages).",
        "smalltalk_empty": "Je n'ai encore aucun document : ajoutez un dossier ou des fichiers dans la page Documents, et je répondrai à partir d'eux.",
        "smalltalk_indexing_one": "Je lis votre premier document : redemandez-moi dans un instant.",
        "smalltalk_indexing_other": "Je lis vos {count} documents : redemandez-moi dans un instant.",
        "smalltalk_thanks": "Avec plaisir ! Posez-moi une autre question sur vos documents quand vous voulez.",
        "smalltalk_bye": "Au revoir, et à bientôt !",
        "smalltalk_what_can_you_do": "Que peux-tu faire ?",
        "not_found_rephrase": "Essayez d'autres mots, ceux de vos documents (une référence produit, le nom d'une procédure…), ou demandez un document entier.",
        "not_found_near": "Documents qui en parlent peut-être : {documents}.",
        "extractive_intro": "Voici ce que j'ai trouvé dans vos documents :",
        "service_unavailable": "Le service de réponse est momentanément indisponible. Réessayez dans un instant.",
        "system_prompt": (
            "Tu es Sourcia, l'assistant documentaire interne de {company}.\n"
            "Tu réponds aux questions des salariés en français, uniquement à partir des extraits de documents fournis.\n\n"
            "Règles strictes :\n"
            "- N'utilise aucune connaissance extérieure aux extraits. N'invente jamais.\n"
            "- Après chaque information, cite l'extrait utilisé avec son numéro entre crochets, par exemple [1] ou [2][3].\n"
            "- Si un extrait répond à la question, même par une règle générale qui couvre le cas demandé (le vin est "
            "de l'alcool, un ordinateur portable est du matériel), réponds en explicitant le lien.\n"
            "- Seulement si aucun extrait ne traite de la question, réponds exactement : « {not_found} » et rien d'autre.\n"
            "- Si l'information n'est que partielle, donne ce que disent les extraits et précise ce qui manque.\n"
            "- Sois clair et concis : phrases courtes, listes à puces pour les étapes, **gras** pour les valeurs importantes.\n"
            "- Ne termine pas par une liste de références ou de sources : elles sont affichées sous la réponse."
        ),
        "rewrite_prompt": (
            "Reformule la dernière question du salarié en une question autonome et complète, "
            "en français, sans y répondre. Renvoie uniquement la question."
        ),
        "excerpts": "Extraits des documents",
        "question": "Question",
        "employee": "Salarié",
        "doc_not_found": "Document introuvable.",
        "file_missing": "Fichier introuvable : {path}",
        "copy_missing": "Copie du document introuvable.",
        "invalid_name": "Nom de fichier invalide.",
        "synced_no_delete": "Ce document vient d'un dossier synchronisé : retirez-le du dossier ou arrêtez la synchronisation.",
        "folder_not_found": "Dossier introuvable.",
        "folder_missing_on_disk": "Dossier introuvable (déplacé, renommé ou disque débranché).",
        "folder_unreadable": "Lecture impossible : {error}",
        "cloud_downloading": "« {name} » est uniquement dans le cloud : téléchargement en cours, réessayez dans un instant.",
        "folder_does_not_exist": "Ce dossier n'existe pas.",
        "folder_too_broad": "Choisissez un dossier plus précis que le dossier personnel ou la racine du disque.",
        "folder_already_synced": "Ce dossier est déjà suivi (dans « {name} »).",
        "folder_parent_conflict": "« {name} » est déjà suivi : retirez-le avant d'ajouter le dossier parent.",
        "page_not_found": "Page inexistante.",
        "pdf_only": "Aperçu en image réservé aux PDF.",
        "unsupported_format": "Format non pris en charge : .{ext}",
        "corrupt_file": "Fichier illisible ou corrompu ({error}).",
        "pdf_password": "PDF protégé par mot de passe.",
        "pdf_no_text": "Aucun texte trouvé, même par reconnaissance de texte (pages blanches ou illisibles).",
        "pdf_no_text_no_ocr": "Aucun texte trouvé : document scanné. Installez Tesseract pour le lire (reconnaissance de texte).",
        "ocr_unavailable": "Les images sont lues par reconnaissance de texte : installez Tesseract pour les lire.",
        "image_no_text": "Aucun texte trouvé dans cette image.",
        "empty_document": "Document vide.",
        "empty_workbook": "Classeur vide.",
        "empty_file": "Fichier vide.",
        "no_usable_text": "Aucun texte exploitable.",
        "indexing_error": "Erreur inattendue pendant l'indexation.",
        "sheet": "Feuille « {name} »",
        "url_scheme": "L'adresse du service doit commencer par https://",
        "no_ai": "Aucun service d'IA n'est configuré.",
        "key_rejected": "Clé API refusée par le service.",
        "service_error": "Le service a répondu une erreur ({code}). Vérifiez le nom du modèle.",
        "server_only_desktop": "Disponible uniquement dans le logiciel de bureau.",
        "interface_missing": "L'interface n'est pas construite : lancez make frontend.",
        "admin_only": "Réservé à l'administrateur (ouvrez la console avec son lien administrateur).",
        "console_only": "Ce Sourcia n'est pas une console d'entreprise.",
        "device_unknown": "Cette application n'est plus inscrite dans la console.",
        "device_revoke_first": "Révoquez l'application avant de la retirer de la liste.",
        "console_unreachable": "La console de l'entreprise ne répond pas à l'adresse {url}.",
        "console_refused": "La console de l'entreprise a refusé la demande ({code}).",
        "settings_locked": "Ces réglages sont imposés par l'administrateur de votre entreprise.",
        "already_managed": "Cette application est déjà gérée par une console d'entreprise.",
        "deployment_key_invalid": "Ce fichier de configuration n'est plus valable : demandez le nouveau à votre service informatique.",
        "email_not_allowed": "Utilisez votre adresse e-mail professionnelle ({domains}).",
        "password_too_short": "Le mot de passe doit faire au moins {n} caractères.",
        "account_exists": "Un compte existe déjà avec cet e-mail : connectez-vous. Mot de passe oublié ? Votre "
        "service informatique peut le réinitialiser.",
        "login_failed": "E-mail ou mot de passe incorrect.",
        "account_disabled": "Ce compte a été désactivé par votre service informatique.",
        "deployment_incomplete": "Indiquez d'abord l'adresse de la console.",
        "install_link_invalid": "Ce lien d'installation n'est plus valable : demandez le nouveau à votre service informatique.",
        "install_missing": "Cette version de Sourcia n'est pas encore disponible.",
        "install_title": "Installer Sourcia — {company}",
        "install_lead": "L'assistant documentaire de votre entreprise. Téléchargez-le : il est déjà configuré pour votre entreprise.",
        "install_download": "Télécharger Sourcia pour {system}",
        "install_macos_1": "Ouvrez le fichier téléchargé : Sourcia apparaît à côté, rangez-le dans Applications.",
        "install_macos_2": "Ouvrez Sourcia. Si macOS dit ne pas pouvoir le vérifier : Réglages Système, Confidentialité et sécurité, Ouvrir quand même.",
        "install_macos_3": "Gardez le fichier de configuration à côté jusqu'à la création de votre compte.",
        "install_macos_command": "Installez-le avec une seule commande : macOS l'ouvre sans rien demander.",
        "install_macos_cmd_1": "Ouvrez Terminal : appuyez sur ⌘ Espace, tapez Terminal, puis Entrée.",
        "install_macos_cmd_2": "Collez la commande (⌘ V) et appuyez sur Entrée.",
        "install_macos_cmd_3": "Sourcia s'installe dans Applications et s'ouvre.",
        "install_macos_zip": "Ou téléchargez l'application (ZIP)",
        "install_copy": "Copier",
        "install_copied": "Copié",
        "install_size": "{size} Mo · ZIP",
        "install_windows_1": "Clic droit sur le fichier téléchargé, puis Extraire tout.",
        "install_windows_2": "Ouvrez Sourcia.exe dans le dossier extrait.",
        "install_windows_3": "Si Windows vous avertit : Informations complémentaires, puis Exécuter quand même (l'application n'est pas signée).",
        "install_linux_1": "Extrayez le fichier téléchargé.",
        "install_linux_2": "Ouvrez Sourcia dans le dossier extrait.",
        "install_linux_3": "Gardez le fichier de configuration à côté.",
        "install_account": "Créez votre compte avec votre e-mail professionnel ({domains}) : les réglages de l'entreprise s'appliquent aussitôt.",
        "install_other_systems": "Un autre système :",
        "install_not_ready": "Votre service informatique n'a pas encore mis Sourcia à disposition ici.",
        "install_privacy": "Vos documents restent sur votre ordinateur.",
        "installer_not_zip": "Envoyez un fichier ZIP (par exemple Sourcia.app compressé, ou le dossier Windows compressé).",
        "installer_too_large": "Fichier trop volumineux (1 Go au maximum).",
        "provisioning_invalid": "Ce n'est pas un fichier de configuration Sourcia.",
        "documents_unreadable_one": "{count} document illisible",
        "documents_unreadable_other": "{count} documents illisibles",
        "index_loading": "Sourcia charge vos documents : réessayez dans quelques secondes.",
        "rclone_missing": "rclone n'est pas installé. Installez-le ({hint}), puis revenez sur cette page.",
        "rclone_failed": "rclone n'a pas pu joindre le cloud.",
        "remote_not_found": "Ce compte cloud n'est plus dans la configuration de rclone.",
        "remote_not_connectable": "Ce service se configure avec la commande rclone config.",
        "remote_connect_running": "Une connexion est déjà en cours : terminez-la dans le navigateur.",
        "remote_copy_failed": "La copie depuis le cloud a échoué : {error}",
        "remote_connect_timeout": "La connexion n'a pas été terminée à temps. Réessayez.",
        "remote_connect_failed": "La connexion a échoué : {error}",
        "model_load_failed": "Ollama n'a pas pu démarrer « {model} » : {detail}. Essayez un autre modèle, par exemple qwen2.5:7b.",
        "embedding_rejected": "Modèle d'embeddings refusé ({code}). Vérifiez son nom.",
        "service_unreachable": "Service injoignable. Vérifiez l'adresse et votre connexion.",
        "model_missing": "Le service ne connaît pas le modèle « {model} ». Vérifiez son nom.",
        "model_missing_ollama": "Le modèle « {model} » n'est pas installé dans Ollama. Lancez : ollama pull {model}",
        "session_expired": "Session expirée.",
        "invalid_token": "Jeton invalide.",
        "request_refused": "Requête refusée.",
        "too_many_attempts": "Trop d'essais : réessayez dans quelques minutes.",
        "backup_unknown": "Cette sauvegarde n'existe plus.",
        "update_unavailable": "Aucune nouvelle version n'est disponible.",
        "update_failed": "La nouvelle version n'a pas pu être téléchargée depuis la console de l'entreprise. "
        "Réessayez plus tard.",
        "update_corrupt": "La version téléchargée ne correspond pas à celle de la console de l'entreprise : rien "
        "n'a été installé. Prévenez votre service informatique.",
        "too_large": "Requête trop volumineuse.",
        "check_input": "Vérifiez les informations saisies.",
        "conversation_not_found": "Conversation introuvable.",
        "answer_in_progress": "Une réponse est encore en cours d'écriture dans cette conversation.",
        "no_answer_in_progress": "Aucune réponse n'est en cours d'écriture dans cette conversation.",
        "answer_not_found": "Réponse introuvable.",
        "reason_no_answer": "Pas de réponse",
        "reason_not_useful": "Jugée pas utile",
        "csv_questions": "date;question;reponse_trouvee;note;commentaire;sources;temps_ms",
        "csv_unanswered": "date;question;motif;commentaire",
        "yes": "oui",
        "no": "non",
        "useful": "utile",
        "not_useful": "pas utile",
        "export_conversation": "Conversation Sourcia",
        "export_sources": "Sources",
        "export_footer": "Réponses générées par Sourcia à partir des documents de l'entreprise. Vérifiez les sources.",
        "page_short": "p. {n}",
        "line_short": "ligne {n}",
        "default_company": "votre entreprise",
        "menu_file": "Fichier",
        "menu_new_question": "Nouvelle question",
        "menu_sync_folder": "Suivre un dossier…",
        "menu_import": "Importer des fichiers…",
        "menu_go": "Aller",
        "menu_go_to": "Aller à… (⌘K)",
        "menu_search": "Recherche",
        "menu_documents": "Documents",
        "menu_stats": "Statistiques",
        "menu_settings": "Réglages",
        "menu_all_files": "Tous les fichiers",
    },
}


def language() -> str:
    lang = get_settings().language
    return lang if lang in MESSAGES else "en"


def t(key: str, **values) -> str:
    """A message in the current language. With `count`, "key_one" or "key_other" when they exist."""
    if "count" in values:
        plural = f"{key}_{'one' if values['count'] == 1 else 'other'}"
        if plural in MESSAGES["en"]:
            key = plural
    text = MESSAGES[language()].get(key) or MESSAGES["en"][key]
    return text.format(**values) if values else text


def all_translations(key: str) -> list[str]:
    """The same message in every language (e.g. to recognise a refusal whatever the language)."""
    return [m[key] for m in MESSAGES.values()]


# Common words ignored by keyword search, for every supported language.
STOPWORDS = set(
    # English
    """a an and are as at be by can do does for from has have he her hers him his how i in is it its of on or our she
    should that the their them there they this to us was we what when where which who why will with you your""".split()
    # French
    + """a ai au aux avec c ce ces cet cette d dans de des du elle en est et etre il ils j je l la le les leur leurs
    lui m ma mais me mes moi mon n ne nos notre nous on ou par pas pour qu que quel quelle quelles quels qui s sa sans
    se ses son sont sur t ta te tes toi ton tu un une vos votre vous y comment combien quoi quand dois doit peut peux
    faut faire fait est-ce""".split()
)

# Plural / derivational endings stripped by the light stemmer (longest first), for every supported language.
SUFFIXES = (
    "ements",
    "ations",
    "ement",
    "ation",
    "euses",
    "ings",
    "euse",
    "eurs",
    "ies",
    "ing",
    "eur",
    "ees",
    "ee",
    "es",
    "ed",
    "s",
    "x",
    "e",
)

# Words that only shape a question ("how long", "what should I do") and say nothing about its topic.
QUESTION_WORDS = set(
    # English
    """what which who whom whose when where why how much many long often soon can could may might must shall should
    would need needs get gets got do does did done make happen happens tell know want allowed allow any anything
    there here my me i am im is are be been being have has had still yet ok please""".split()
    # French
    + """quel quelle quels quelles qui quoi quand ou comment combien pourquoi dois doit devons faut peut peux puis
    pouvons veux voudrais sais savoir est-ce y-a-t-il existe il elle ils elles je tu on t temps""".split()
)

# Business thesaurus: words that are used for one another in company documents, in every supported language.
# Keyword search also looks for the other words of a group, with a lower weight. Keep groups specific: a common
# word in a group would pull unrelated passages.
SYNONYMS = [
    # Time off and HR
    "leave vacation vacations holiday holidays pto congé congés vacances",
    "telework teleworking remote homeworking télétravail distanciel",
    "sick ill illness sickness maladie malade",
    "probation probationary trial essai",
    "newcomer newcomers hire hires recruit onboarding arrivant arrivants embauche intégration",
    "mentor buddy tutor parrain marraine tuteur",
    "salary wage wages compensation salaire rémunération paie",
    "bonus prime",
    "overtime supplémentaires",
    # Equipment and IT
    "laptop computer notebook pc ordinateur portable",
    "stolen theft steal lost loss vol volé perdu perte",
    "email e-mail mail mails emails courriel courriels",
    "suspicious phishing scam fraud spam suspect hameçonnage arnaque",
    "usb stick sticks",
    "password passwords passcode passphrase",
    # Safety
    "accident crash collision injury injured hurt wound blessure blessé accrochage",
    "ear ears hearing noise auditive bruit",
    "glasses goggles lunettes",
    "shoes boots footwear chaussures",
    "fire evacuation emergency incendie évacuation urgence",
    "aider aiders secouriste secouristes",
    # Money
    "lunch dinner meal meals food restaurant repas déjeuner dîner",
    "fly flight flights plane airplane avion",
    "receipt receipts expense expenses reimbursement reimbursed refund claim frais justificatif justificatifs remboursement",
    "late overdue delay retard impayé",
    "pay pays paid paying payment payments payable payer paiement paiements payé",
    "price prices cost costs tariff prix tarif coût",
    "km kilometre kilometres kilometer kilometers mileage kilométrique kilomètre kilomètres",
    # Customers, suppliers and products
    "client clients customer customers",
    "broken defective defect faulty damaged fault breakdown cassé cassée défectueux défectueuse défaut panne endommagé abîmé",
    "maintenance servicing upkeep entretien maintenance",
    "warranty guarantee guaranteed cover covered coverage garantie garanti garantis couvert couverts couverture",
    "increase increases increased rise raise hike augmentation augmenter augmentent hausse",
    "supplier suppliers vendor vendors provider fournisseur fournisseurs prestataire",
    "delivery shipping livraison expédition",
    "stock inventory availability available disponible disponibilité",
    "court tribunal litigation dispute disputes litige",
    "terminate termination cancel cancellation résiliation résilier",
    # Organisation
    "charge responsible manager head responsable chef",
    "car cars vehicle vehicles voiture voitures véhicule véhicules",
    "private personal own privé personnel",
    "parking park stationnement",
    "schedule timetable hours horaires",
    "training course formation",
]

# Common verbs, adverbs and vague nouns. They rarely carry the topic of a question, so a document that lacks them
# can still answer it: they count little when judging whether the documents cover a question.
GENERIC_WORDS = set(
    # English
    """say said tell told ask asked give gave given giving take took taken taking bring brought put keep kept let
    see seen look looking find found receive received get send sent submit submitted spend spent use used using
    go going went come came coming leave left start started stop stopped help helped happen happened try tried
    think thought mean means feel need needed someone somebody something anyone anybody anything everyone people
    person thing things way ways kind sort today yesterday tomorrow now currently soon later recently again also
    just only really very slightly quite usually generally normally exactly right wrong good bad new old next last
    first second big small whole fast quickly myself yourself himself herself ourselves themselves travel travelling
    traveling trip""".split()
    # French
    + """dire dit demander demande donner donne prendre pris mettre garder voir regarder trouver recevoir reçu reçue
    envoyer utiliser aller venir arriver essayer penser vouloir faire fait fais font avoir ai as avons ont etre suis
    es sommes etes devoir prevenir poser depenser payer savoir connaitre falloir rester passer quelqu chose personne
    gens aujourd hui hier demain maintenant bientot encore aussi juste seulement vraiment tres moi toi lui eux leur
    mon ma mes ton ta tes son sa ses notre votre nouveau nouvelle nouveaux prochain prochaine dernier derniere premier
    premiere grand petit bon bien mal legerement vite rapidement cas chose truc bizarre""".split()
)
