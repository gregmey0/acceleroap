package fr.lapec.acceleroap

/** Où en est l'envoi d'une journée. */
enum class DayStatus {
    /** Enregistrement en cours sur cette journée. */
    RECORDING,
    /** Dans la file d'envoi : partira dès que le réseau le permet. */
    WAITING,
    /** Refusée par le serveur (lien expiré, mot de passe…) : demande une action. */
    REFUSED,
    /** Reçue par le serveur, qui l'a confirmé. */
    SENT,
    /** Remise à la main et confirmée par la personne. */
    DELIVERED,
    /** Seulement sur ce téléphone. */
    LOCAL;

    /** Une journée ne peut être effacée que si elle est en sécurité ailleurs. */
    val erasable: Boolean get() = this == SENT || this == DELIVERED

    companion object {
        /**
         * @param sentAt      début de préparation de la dernière archive reçue par le serveur
         * @param deliveredAt moment où la personne a confirmé une remise à la main
         * @param lastDataMs  dernière écriture dans le dossier de la journée
         *
         * Des mesures ajoutées après l'envoi (deuxième enregistrement le même jour) rendent la
         * journée « à envoyer » : la version reçue est incomplète.
         */
        fun of(recording: Boolean, pending: Boolean, refused: Boolean, sentAt: Long?, deliveredAt: Long?, lastDataMs: Long): DayStatus = when {
            recording -> RECORDING
            pending && refused -> REFUSED
            pending -> WAITING
            sentAt != null && sentAt >= lastDataMs -> SENT
            deliveredAt != null && deliveredAt >= lastDataMs -> DELIVERED
            else -> LOCAL
        }
    }
}
