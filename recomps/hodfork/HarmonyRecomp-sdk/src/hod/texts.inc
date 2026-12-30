// texts.h's table: HOD_TEXT(name, place, en, ja, de, fr, es, it). Rules in texts.h.

// ---- Settings: OpenHoD's row (ports/settings_pages.cpp)
HOD_TEXT(kGraphicsRow, kSettingsRow, "Graphics", "グラフィック", "Grafik", "Graphismes", "Gráficos", "Grafica")
HOD_TEXT(kGraphicsRowHelp, kHelp, "Frame rate, upscaling, scaling, sprite filtering and the display.",
         "フレームレートや拡大方法、画面表示を変更します", "Bildrate, Vergrößerung, Sprite-Filter und Anzeige ändern.",
         "Changer la fréquence d'images, l'agrandissement et l'affichage.",
         "Configura los fotogramas, la ampliación y la pantalla.",
         "Modifica fotogrammi, ingrandimento, filtro e schermo.")

// ---- Settings: OpenHoD's second row, and the Online page (online_page.cpp, ports/online_page_game.cpp)
HOD_TEXT(kOnlineRow, kSettingsRow, "Online", "オンライン", "Online", "En ligne", "En línea", "Online")
HOD_TEXT(kOnlineRowHelp, kHelp, "Your name online, who can join you, and who is in the room.", "名前や参加できる人の設定、ルームの様子を確認します",
         "Dein Name online, wer beitreten kann und wer im Raum ist.",
         "Votre nom en ligne, qui peut vous rejoindre et qui est là.",
         "Tu nombre en línea, quién puede unirse y quién está en la sala.",
         "Il tuo nome online, chi può unirsi e chi è nella stanza.")
HOD_TEXT(kOnlineTitle, kTitle, "Online", "オンライン", "Online", "En ligne", "En línea", "Online")
HOD_TEXT(kOlNameFrom, kPageLabel, "Name shown", "表示する名前", "Name", "Nom affiché", "Nombre visible", "Nome mostrato")
HOD_TEXT(kOlNameFromHelp, kHelp, "Your name in a Steam room. Players there can still see your Steam account.",
         "Steamルームでの名前です。Steamアカウントは他の人にも見えます",
         "Dein Name im Steam-Raum. Dein Steam-Konto sehen andere dort trotzdem.",
         "Votre nom dans un salon Steam. Votre compte Steam y reste visible.",
         "Tu nombre en una sala de Steam. Allí tu cuenta de Steam sigue a la vista.",
         "Il tuo nome in una stanza Steam. Lì il tuo account Steam resta visibile.")
HOD_TEXT(kOlOwnName, kPageValue, "My own", "自分の名前", "Eigener", "Le mien", "El mío", "Il mio")
HOD_TEXT(kOlName, kPageLabel, "My name", "自分の名前", "Mein Name", "Mon nom", "Mi nombre", "Il mio nome")
HOD_TEXT(kOlNameHelp, kHelp, "Your own name online, up to 15 letters. Press A to write it.",
         "オンラインの名前です（15文字まで）。Aボタンで入力します", "Dein eigener Name, bis zu 15 Zeichen. A: schreiben.",
         "Votre propre nom, 15 lettres au plus. A : l'écrire.", "Tu propio nombre, hasta 15 letras. A: escribirlo.",
         "Il tuo nome, fino a 15 lettere. A: per scriverlo.")
HOD_TEXT(kOlPlay, kPageLabel, "Play online", "オンライン", "Online spielen", "Jouer en ligne", "Jugar en línea", "Gioca online")
HOD_TEXT(kOlPlayOffHelp, kHelp, "Off: you play alone. You can still join others from HoD Tools.",
         "一人で遊びます。HoD Toolsから他の人に参加できます", "Aus: Du spielst allein. Über HoD Tools kannst du beitreten.",
         "Sans : vous jouez seul. HoD Tools permet de rejoindre un salon.",
         "No: juegas en solitario. Desde HoD Tools puedes unirte a otros.",
         "No: giochi in solitario. Da HoD Tools puoi unirti ad altri.")
HOD_TEXT(kOlPlayCodeHelp, kHelp, "Each start opens a room for players with its code. No player sees your address.",
         "始めるたびに、コードで入れるルームを開きます", "Jeder Start öffnet einen Raum mit Code. Kein Spieler sieht deine Adresse.",
         "Chaque démarrage ouvre un salon à code. Votre adresse reste cachée.",
         "Cada inicio abre una sala con código. Nadie ve tu dirección.",
         "Ogni avvio apre una stanza con codice. Nessuno vede il tuo indirizzo.")
HOD_TEXT(kOlPlaySteamHelp, kHelp, "Each start of the game opens a Steam room, until you turn it off.",
         "ゲームを始めるたびにSteamルームを開きます", "Jeder Start öffnet einen Steam-Raum, bis du es ausschaltest.",
         "Chaque démarrage ouvre un salon Steam, jusqu'à l'arrêt ici.",
         "Cada inicio abre una sala de Steam, hasta que lo quites.",
         "Ogni avvio apre una stanza Steam, finché non lo togli.")
HOD_TEXT(kOlPlayDirectHelp, kHelp, "Each start opens a room that others join with your direct code.",
         "始めるたびに、直通コードで入れるルームを開きます", "Jeder Start öffnet einen Raum für Spieler mit deinem Code.",
         "Chaque démarrage ouvre un salon accessible avec votre code.",
         "Cada inicio abre una sala a la que se entra con tu código.",
         "Ogni avvio apre una stanza in cui si entra col tuo codice.")
HOD_TEXT(kOlCode, kPageValue, "Room code", "コード", "Raumcode", "Par code", "Con código", "Con codice")
HOD_TEXT(kOlSteam, kPageValue, "Steam", "Steam", "Steam", "Steam", "Steam", "Steam")
HOD_TEXT(kOlDirect, kPageValue, "Direct", "直通", "Direkt", "Direct", "Directo", "Diretto")
HOD_TEXT(kOlWho, kPageLabel, "Who can join", "参加できる人", "Wer beitritt", "Qui peut venir", "Quién entra", "Chi può unirsi")
HOD_TEXT(kOlFriends, kPageValue, "Friends", "フレンド", "Freunde", "Amis", "Amigos", "Amici")
HOD_TEXT(kOlInvited, kPageValue, "Invite only", "招待のみ", "Eingeladene", "Invités", "Invitados", "Invitati")
HOD_TEXT(kOlEveryone, kPageValue, "Everyone", "全員", "Alle", "Tous", "Todos", "Tutti")
HOD_TEXT(kOlFriendsHelp, kHelp, "Your Steam friends. The room number lets nobody else in.", "Steamのフレンドだけです。番号だけでは入れません",
         "Deine Steam-Freunde. Die Raumnummer lässt sonst niemanden ein.",
         "Vos amis Steam. Le numéro du salon ne suffit pas aux autres.",
         "Tus amigos de Steam. El número de sala no sirve a otros.",
         "I tuoi amici Steam. Il numero della stanza non basta ad altri.")
HOD_TEXT(kOlInvitedHelp, kHelp, "Whoever has the room number. Give it only to players you want.", "ルーム番号を知っている人だけです。番号は大切に",
         "Wer die Raumnummer hat. Gib sie nur, wem du willst.",
         "Quiconque a le numéro du salon. Ne le donnez qu'à vos invités.",
         "Quien tenga el número de sala. Dáselo solo a quien quieras.",
         "Chi ha il numero della stanza. Dallo solo a chi vuoi.")
HOD_TEXT(kOlEveryoneHelp, kHelp, "Anyone, strangers too: Steam can show your room to people who search.",
         "知らない人も入れます。Steamの検索に出ることがあります", "Alle, auch Fremde: Über Steams Suche ist dein Raum zu finden.",
         "Tout le monde, même des inconnus : Steam peut montrer votre salon.", "Cualquiera, también extraños: Steam puede mostrar tu sala.",
         "Chiunque, anche estranei: Steam può mostrare la tua stanza.")
HOD_TEXT(kOlRoute, kPageLabel, "Steam route", "Steam経路", "Steam-Weg", "Route Steam", "Ruta de Steam", "Percorso Steam")
HOD_TEXT(kOlRelayOnly, kPageValue, "Relay only", "中継のみ", "Nur Relais", "Relais seul", "Solo relé", "Solo relay")
HOD_TEXT(kOlRouteDirect, kPageValue, "Direct too", "直接も可", "Direkt", "Direct", "Directa", "Diretto")
HOD_TEXT(kOlRouteRelayHelp, kHelp, "On Steam only through its servers: Steam players can't see your address.",
         "Steamはサーバー経由のみ。Steamの人に住所(IP)は見えません", "Über Steams Server: Steam-Spieler sehen deine Adresse nicht.",
         "Par les serveurs de Steam : ses joueurs ne voient pas votre adresse.", "Por los servidores de Steam: sus jugadores no ven tu dirección.",
         "Tramite i server di Steam: i suoi giocatori non vedono il tuo indirizzo.")
HOD_TEXT(kOlRouteDirectHelp, kHelp, "Can be faster. Steam players who allow it too can see your address.",
         "速くなることがあります。同じ設定の人に住所(IP)が見えます", "Oft schneller. Wer es auch erlaubt, kann deine Adresse sehen.",
         "Parfois plus rapide. Ceux qui l'acceptent aussi voient votre adresse.", "Puede ir más rápido. Quien también lo permita ve tu dirección.",
         "Può essere più veloce. Chi lo permette anche vede il tuo indirizzo.")
HOD_TEXT(kOlDirectToo, kPageLabel, "Direct", "直通", "Direkt", "Direct", "Directo", "Diretto")
HOD_TEXT(kOlDirectTooHelp, kHelp, "On: players without Steam can join with your direct code (it holds your address).",
         "オン：Steamのない人も直通コードで参加可（住所(IP)を含む）", "An: Auch ohne Steam, mit deinem Code. Er enthält deine Internetadresse.",
         "Avec : sans Steam aussi, avec votre code. Il contient votre adresse.", "Sí: sin Steam también, con tu código. Contiene tu dirección.",
         "On: anche senza Steam, col tuo codice. Contiene il tuo indirizzo.")
HOD_TEXT(kOlRouter, kPageLabel, "Open router port", "ポート開放", "Router öffnen", "Port du routeur", "Abrir el router",
         "Porta del router")
HOD_TEXT(kOlRouterHelp, kHelp, "Asks your router to let direct joiners in from the internet.", "直通の参加者を通すようルーターに頼みます",
         "Bittet den Router, Spieler aus dem Internet einzulassen.",
         "Demande au routeur de laisser entrer les joueurs d'Internet.",
         "Pide al router que deje entrar a jugadores de Internet.",
         "Chiede al router di far entrare giocatori da Internet.")
HOD_TEXT(kOlPort, kPageLabel, "Port", "ポート", "Port", "Port", "Puerto", "Porta")
HOD_TEXT(kOlPortHelp, kHelp, "The UDP port for direct joiners. Leave it unless something else uses it.",
         "直通用のUDPポートです。普通は変えなくて大丈夫です", "UDP-Port für Spieler mit Code. Normalerweise so lassen.",
         "Port UDP des joueurs avec code. À laisser tel quel, sauf conflit.",
         "Puerto UDP para quien entra con código. Mejor no cambiarlo.",
         "Porta UDP per chi entra col codice. Di solito va bene così.")
HOD_TEXT(kOlCopyRoomCode, kPageLabel, "Copy room code", "コードをコピー", "Code kopieren", "Copier le code", "Copiar código",
         "Copia il codice")
HOD_TEXT(kOlCopyRoomCodeHelp, kHelp, "Copies the room code. Send it to the players you want in your room.",
         "ルームコードをコピーします。参加してほしい人に送ってください", "Kopiert den Raumcode. Schick ihn denen, die beitreten sollen.",
         "Copie le code du salon. Envoyez-le à ceux que vous invitez.",
         "Copia el código de la sala. Envíalo a quien quieras invitar.",
         "Copia il codice della stanza. Invialo a chi vuoi invitare.")
HOD_TEXT(kOlCopyRoom, kPageLabel, "Copy room number", "番号をコピー", "Nummer kopieren", "Copier le numéro", "Copiar número",
         "Copia il numero")
HOD_TEXT(kOlCopyRoomHelp, kHelp, "Copies the Steam room's number, for players who join with HoD Tools.",
         "HoD Toolsで参加する人に教える番号をコピーします", "Kopiert die Raumnummer für Spieler, die mit HoD Tools beitreten.",
         "Copie le numéro du salon, pour ceux qui passent par HoD Tools.",
         "Copia el número de la sala, para quien entra con HoD Tools.",
         "Copia il numero della stanza, per chi entra con HoD Tools.")
HOD_TEXT(kOlCopyCode, kPageLabel, "Copy direct code", "コードをコピー", "Code kopieren", "Copier le code", "Copiar código",
         "Copia il codice")
HOD_TEXT(kOlCopyCodeHelp, kHelp, "Copies your direct code. It holds your internet address: friends only.",
         "直通コードをコピーします。住所(IP)を含むため友達だけに", "Kopiert deinen Code. Er enthält deine Internetadresse: nur für Freunde.",
         "Copie votre code. Il contient votre adresse Internet : amis seulement.",
         "Copia tu código. Contiene tu dirección de Internet: solo amigos.",
         "Copia il tuo codice. Contiene il tuo indirizzo Internet: solo amici.")
HOD_TEXT(kOlShowCodes, kPageLabel, "Show codes", "コード表示", "Codes zeigen", "Afficher codes", "Ver códigos", "Mostra codici")
HOD_TEXT(kOlShowCodesHelp, kHelp, "Hidden at each start, so nobody watching your screen can read them.",
         "画面を見ている人に読まれないよう、最初は隠れています", "Zuerst verdeckt, damit niemand sie auf deinem Bildschirm liest.",
         "Cachés au départ, pour que personne ne les lise à l'écran.",
         "Ocultos al empezar, para que nadie los lea en tu pantalla.",
         "Nascosti all'avvio, così nessuno li legge sullo schermo.")
HOD_TEXT(kOlHidden, kPageValue, "Hidden", "非表示", "Verdeckt", "Cachés", "Ocultos", "Nascosti")
HOD_TEXT(kOlShown, kPageValue, "Shown", "表示", "Sichtbar", "Visibles", "Visibles", "Visibili")
HOD_TEXT(kOlDiscord, kPageLabel, "Discord Join", "Discord参加", "Discord-Beitritt", "Via Discord", "Con Discord", "Con Discord")
HOD_TEXT(kOlDiscordHelp, kHelp, "Discord shows your game. In a Friends room, only your Steam friends can join.", "Discordにゲームを表示します。フレンドのルームにはSteamのフレンドだけ入れます",
         "Discord zeigt dein Spiel. In einen Raum für Freunde kommen nur Steam-Freunde.",
         "Discord montre votre jeu. Dans un salon d'amis, seuls vos amis Steam entrent.",
         "Discord muestra tu juego. En una sala de amigos solo entran tus amigos de Steam.",
         "Discord mostra il gioco. In una stanza per amici entrano solo i tuoi amici Steam.")
HOD_TEXT(kOlDiscordCodes, kPageLabel, "Join by code", "コードで参加", "Beitritt: Code", "Avec code", "Con código", "Con codice")
HOD_TEXT(kOlDiscordCodesHelp, kHelp, "Discord offers Join in code rooms: anyone who sees your status could come in.",
         "コードのルームもDiscordから参加可。状態が見える人は誰でも入れます", "Discord zeigt Beitreten: Wer deinen Status sieht, kann in den Code-Raum.",
         "Discord propose de rejoindre : qui voit votre statut peut entrer.",
         "Discord ofrece unirse: quien vea tu estado podrá entrar.",
         "Discord offre di unirsi: chi vede il tuo stato può entrare.")
HOD_TEXT(kOlDiscordMods, kPageLabel, "Name mods", "MOD名の表示", "Mods nennen", "Citer les mods", "Mostrar mods", "Mostra le mod")
HOD_TEXT(kOlDiscordModsHelp, kHelp, "Discord names the mods others need to join your room.",
         "参加に必要なMODの名前をDiscordに表示します", "Discord nennt die Mods, die man zum Beitreten braucht.",
         "Discord cite les mods qu'il faut pour vous rejoindre.",
         "Discord muestra los mods que hacen falta para unirse.", "Discord mostra le mod che servono per unirsi.")
HOD_TEXT(kOlRestart, kPageLabel, "Restart now", "再起動", "Neu starten", "Redémarrer", "Reiniciar", "Riavvia")
HOD_TEXT(kOlRestartHelp, kHelp, "Starts the game again, so that what is marked * counts now.", "ゲームを再起動し、*の設定をすぐ反映します",
         "Startet das Spiel neu, damit alles mit * sofort gilt.",
         "Relance le jeu pour que tout ce qui a un * compte dès maintenant.",
         "Reinicia el juego para que lo marcado con * valga ya.", "Riavvia il gioco, così ciò che ha * vale subito.")
HOD_TEXT(kOlRestartAsk, kHelp, "Start the game again now? A: yes, B: no.", "今すぐ再起動しますか？　A：はい　B：いいえ",
         "Das Spiel jetzt neu starten? A: ja, B: nein.", "Relancer le jeu maintenant ? A : oui, B : non.",
         "¿Reiniciar el juego ahora? A: sí, B: no.", "Riavviare il gioco adesso? A: sì, B: no.")
HOD_TEXT(kOlRestartRoom, kHelp, "Your room closes for everyone. Restart now? A: yes, B: no.",
         "ルームが閉じます。再起動しますか？　A：はい　B：いいえ", "Dein Raum schließt für alle. Neu starten? A: ja, B: nein.",
         "Votre salon ferme pour tous. Relancer ? A : oui, B : non.",
         "Tu sala se cierra para todos. ¿Reiniciar? A: sí, B: no.",
         "La stanza si chiude per tutti. Riavviare? A: sì, B: no.")
HOD_TEXT(kOlPressA, kPageValue, "Press A", "Aボタン", "A drücken", "Touche A", "Pulsa A", "Premi A")
HOD_TEXT(kOlCopied, kHelp, "Copied. You can paste it now.", "コピーしました。貼り付けできます", "Kopiert. Du kannst es jetzt einfügen.",
         "Copié. Vous pouvez le coller maintenant.", "Copiado. Ya puedes pegarlo.", "Copiato. Ora puoi incollarlo.")
HOD_TEXT(kOlBadPort, kHelp, "Not changed: a port is a number from 1024 to 65535.", "変更していません。ポートは1024から65535までです",
         "Nicht geändert: Ein Port ist eine Zahl von 1024 bis 65535.", "Pas de changement : un port va de 1024 à 65535.",
         "Sin cambios: un puerto va de 1024 a 65535.", "Non cambiato: una porta va da 1024 a 65535.")
HOD_TEXT(kOlPickHelp, kHelp, "A: add a letter. B: back, nothing changed. Or type on a keyboard.",
         "A：入力　B：変更せず戻る　キーボードでも入力できます", "A: Zeichen setzen. B: zurück ohne Änderung. Oder Tastatur.",
         "A : ajouter. B : retour sans changement. Ou bien au clavier.",
         "A: añadir. B: volver sin cambios. O escribe con el teclado.",
         "A: aggiungi. B: indietro senza modifiche. O usa la tastiera.")
HOD_TEXT(kOlBoxText, kNotice, "Up to 15 letters without accents.", "15文字まで（半角英数字と記号）", "Bis zu 15 Zeichen, ohne Umlaute.",
         "15 lettres au plus, sans accents.", "Hasta 15 letras, sin acentos.", "Fino a 15 lettere, senza accenti.")
HOD_TEXT(kOlBoxPort, kNotice, "A number from 1024 to 65535.", "1024から65535までの数字", "Eine Zahl von 1024 bis 65535.",
         "Un nombre de 1024 à 65535.", "Un número de 1024 a 65535.", "Un numero da 1024 a 65535.")
HOD_TEXT(kOlBoxOk, kNotice, "OK", "OK", "OK", "OK", "Aceptar", "OK")
HOD_TEXT(kOlBoxCancel, kNotice, "Cancel", "キャンセル", "Abbrechen", "Annuler", "Cancelar", "Annulla")
// the left page: this start, and the room
HOD_TEXT(kOlNotOnline, kPageHead, "Not online", "オフライン", "Nicht online", "Hors ligne", "Sin conexión", "Non online")
HOD_TEXT(kOlStarting, kPageHead, "Going online...", "接続しています...", "Gehe online...", "Connexion...", "Conectando...",
         "Connessione...")
HOD_TEXT(kOlJoining, kPageHead, "Joining a room...", "ルームに参加中...", "Trete einem Raum bei...", "Entrée dans un salon...",
         "Entrando en una sala...", "Entro in una stanza...")
HOD_TEXT(kOlOurSteam, kPageHead, "Online: your room, on Steam", "オンライン：自分のSteamルーム", "Online: dein Raum auf Steam",
         "En ligne : votre salon Steam", "En línea: tu sala en Steam", "Online: la tua stanza Steam")
HOD_TEXT(kOlOurDirect, kPageHead, "Online: your room", "オンライン：自分のルーム", "Online: dein Raum", "En ligne : votre salon",
         "En línea: tu sala", "Online: la tua stanza")
HOD_TEXT(kOlTheirs, kPageHead, "Online: another player's room", "オンライン：他の人のルーム", "Online: Raum eines anderen",
         "En ligne : chez un autre joueur", "En línea: sala de otro jugador", "Online: stanza di un altro")
HOD_TEXT(kOlFailed, kPageHead, "Not online: it did not work", "オフライン：接続できませんでした", "Nicht online: Es ging nicht",
         "Hors ligne : échec", "Sin conexión: no funcionó", "Non online: non è riuscito")
HOD_TEXT(kOlLeft, kPageHead, "Not online: you left the room", "オフライン：ルームを出ました", "Nicht online: Raum verlassen",
         "Hors ligne : salon quitté", "Sin conexión: saliste de la sala", "Non online: hai lasciato la stanza")
HOD_TEXT(kOlNextOff, kPageLine, "Next start: you play alone", "次回：一人で遊びます", "Nächster Start: allein",
         "Prochain démarrage : seul", "Próximo inicio: en solitario", "Prossimo avvio: in solitario")
HOD_TEXT(kOlNextFriends, kPageLine, "Next start: Steam, friends can join", "次回：Steam、フレンドが参加可",
         "Nächster Start: Steam, für Freunde", "Prochain démarrage : Steam, amis", "Próximo inicio: Steam, amigos",
         "Prossimo avvio: Steam, amici")
HOD_TEXT(kOlNextInvited, kPageLine, "Next start: Steam, by room number", "次回：Steam、ルーム番号で参加",
         "Nächster Start: Steam, per Raumnummer",
         "Prochain démarrage : Steam, par numéro",
         "Próximo inicio: Steam, con el número",
         "Prossimo avvio: Steam, con il numero")
HOD_TEXT(kOlNextEveryone, kPageLine, "Next start: Steam, anyone can join", "次回：Steam、誰でも参加可",
         "Nächster Start: Steam, für alle", "Prochain démarrage : Steam, tous", "Próximo inicio: Steam, todos",
         "Prossimo avvio: Steam, tutti")
HOD_TEXT(kOlNextCode, kPageLine, "Next start: a room with a room code", "次回：ルームコードのルーム", "Nächster Start: Raum mit Raumcode",
         "Prochain démarrage : salon à code", "Próximo inicio: sala con código", "Prossimo avvio: stanza con codice")
HOD_TEXT(kOlNextDirect, kPageLine, "Next start: a room by direct code", "次回：直通コードのルーム", "Nächster Start: Raum mit Code",
         "Prochain démarrage : salon par code", "Próximo inicio: sala por código", "Prossimo avvio: stanza col codice")
HOD_TEXT(kOlNextCodeToo, kPageLine, "and players with your direct code", "直通コードでも参加可", "und Spieler mit deinem Code",
         "et les joueurs avec votre code", "y quien tenga tu código", "e chi ha il tuo codice")
HOD_TEXT(kOlPhone, kPageLine, "Rooms are opened and joined in the app", "ルームはアプリから開きます", "Räume öffnest du in der App",
         "Les salons s'ouvrent dans l'appli", "Las salas se abren en la app", "Le stanze si aprono nell'app")
HOD_TEXT(kOlFriendsNow, kPageLine, "Your Steam friends can join.", "Steamのフレンドが参加できます",
         "Deine Steam-Freunde können beitreten.", "Vos amis Steam peuvent venir.", "Tus amigos de Steam pueden entrar.",
         "I tuoi amici Steam possono unirsi.")
HOD_TEXT(kOlInvitedNow, kPageLine, "Whoever has the room number can join.", "ルーム番号を知る人が参加できます",
         "Wer die Raumnummer hat, kann beitreten.",
         "Le numéro du salon permet de venir.",
         "Entra quien tenga el número de sala.",
         "Entra chi ha il numero della stanza.")
HOD_TEXT(kOlEveryoneNow, kPageLine, "Anyone can join, strangers too.", "知らない人も参加できます", "Alle können beitreten, auch Fremde.",
         "Tout le monde peut venir.", "Puede entrar cualquiera.", "Chiunque può unirsi.")
HOD_TEXT(kOlCodeNow, kPageLine, "Players with your direct code can join.", "直通コードで参加できます",
         "Spieler mit deinem Code können rein.", "Votre code suffit pour venir.", "Se entra con tu código.",
         "Si entra col tuo codice.")
HOD_TEXT(kOlRoomCodeNow, kPageLine, "Players with the room code can join.", "ルームコードで参加できます",
         "Wer den Raumcode hat, kann rein.", "Le code du salon suffit pour venir.", "Se entra con el código de sala.",
         "Si entra col codice della stanza.")
HOD_TEXT(kOlNoAddress, kPageLine, "No player sees another's address.", "住所(IP)は他の人に見えません", "Kein Spieler sieht andere Adressen.",
         "Aucun joueur ne voit les adresses.", "Nadie ve la dirección de otro.", "Nessuno vede l'indirizzo altrui.")
// room codes can't be used: why, and the other ways in their order
HOD_TEXT(kOlCodesDown, kPageLine, "Room codes don't work right now.", "ルームコードは今使えません", "Raumcodes gehen gerade nicht.",
         "Les codes ne marchent pas en ce moment.", "Los códigos no funcionan ahora.", "I codici ora non funzionano.")
HOD_TEXT(kOlCodesUntil, kPageLine, "Room codes don't work until {0}.", "ルームコードは{0}まで使えません", "Raumcodes gehen erst wieder am {0}.",
         "Pas de codes de salon avant le {0}.", "No hay códigos de sala hasta {0}.", "Niente codici fino al {0}.")
HOD_TEXT(kOlCodesUntilTime, kPageLine, "Room codes don't work until {0}.", "ルームコードは{0}まで使えません", "Raumcodes gehen erst wieder um {0}.",
         "Pas de codes de salon avant {0}.", "No hay códigos de sala hasta las {0}.", "Niente codici fino alle {0}.")
HOD_TEXT(kOlCodesUdp, kPageLine, "This network blocks room codes.", "この回線ではルームコードを使えません", "Dieses Netzwerk sperrt Raumcodes.",
         "Ce réseau bloque les codes de salon.", "Esta red bloquea los códigos.", "Questa rete blocca i codici.")
HOD_TEXT(kOlCodesElse, kPageLine, "Choose Steam, or Direct (shows your address).", "Steamか直通を選べます(直通はIPが見えます)",
         "Nimm Steam oder Direkt (zeigt Adresse).", "Steam, ou Direct (adresse visible).",
         "Usa Steam o Directo (muestra tu dirección).", "Usa Steam o Diretto (mostra l'indirizzo).")
HOD_TEXT(kOlCodesElseDirect, kPageLine, "You can choose Direct (shows your address).", "直通を選べます(IPが見えます)",
         "Direkt geht auch (zeigt deine Adresse).", "Direct reste possible (adresse visible).",
         "Puedes usar Directo (muestra tu dirección).", "Puoi usare Diretto (mostra l'indirizzo).")
HOD_TEXT(kOlCodeUnknown, kPageLine, "No room has this code. Ask for a new one.", "このコードのルームはありません",
         "Kein Raum hat diesen Code.", "Aucun salon n'a ce code.", "Ninguna sala tiene este código.", "Nessuna stanza ha questo codice.")
HOD_TEXT(kOlCodeClosed, kPageLine, "The room takes nobody now. Try again soon.", "今は参加できません。少し後でもう一度", "Der Raum nimmt gerade niemanden auf.",
         "Le salon est fermé pour l'instant.", "La sala no admite a nadie ahora.", "La stanza ora non accetta nessuno.")
HOD_TEXT(kOlCodeFull, kPageLine, "The room is full.", "ルームは満員です", "Der Raum ist voll.", "Le salon est complet.", "La sala está llena.",
         "La stanza è piena.")
HOD_TEXT(kOlCodeOver, kPageLine, "The host closed the room.", "ホストがルームを閉じました", "Der Host hat den Raum geschlossen.",
         "L'hôte a fermé le salon.", "El anfitrión cerró la sala.", "L'host ha chiuso la stanza.")
HOD_TEXT(kOlCodeReplaced, kPageLine, "You joined again from another start.", "別の起動から参加し直しました", "Du bist mit einem anderen Start drin.",
         "Vous êtes revenu par un autre démarrage.", "Entraste de nuevo desde otro inicio.", "Sei rientrato da un altro avvio.")
HOD_TEXT(kOlCodesSlow, kPageLine, "Too many tries. Wait some minutes.", "試行が多すぎます。数分お待ちください", "Zu viele Versuche. Warte einige Minuten.",
         "Trop d'essais. Attendez quelques minutes.", "Demasiados intentos. Espera unos minutos.", "Troppi tentativi. Attendi qualche minuto.")
HOD_TEXT(kOlCodesOld, kPageLine, "Room codes need a newer OpenHoD.", "ルームコードには新しいOpenHoDが必要です", "Raumcodes brauchen ein neueres OpenHoD.",
         "Il faut un OpenHoD plus récent.", "Hace falta un OpenHoD más nuevo.", "Serve un OpenHoD più recente.")
// while the room runs: no more passes from the room server, or no line to it
HOD_TEXT(kOlCodesEnd, kPageLine, "Free amount used up: ends at {0}.", "無料分が終了：{0}に終わります", "Freimenge verbraucht: Ende um {0}.",
         "Quota gratuit épuisé : fin à {0}.", "Cuota gratuita agotada: fin a las {0}.", "Quota gratuita finita: fine alle {0}.")
HOD_TEXT(kOlCodesEnding, kPageLine, "This room ends at {0}.", "このルームは{0}に終わります", "Dieser Raum endet um {0}.",
         "Ce salon se termine à {0}.", "Esta sala termina a las {0}.", "Questa stanza finisce alle {0}.")
HOD_TEXT(kOlCodesAway, kPageLine, "Nobody new can join right now.", "今は新しい人が参加できません", "Gerade kann niemand Neues beitreten.",
         "Personne d'autre ne peut venir.", "Ahora no puede entrar nadie más.", "Ora non può entrare nessun altro.")
HOD_TEXT(kOlPortOpen, kPageLine, "Direct code: router port {0} is open", "直通：ポート{0}は開いています",
         "Code: Router-Port {0} ist offen", "Code : port {0} du routeur ouvert", "Código: puerto {0} del router abierto",
         "Codice: porta {0} del router aperta")
HOD_TEXT(kOlPortLan, kPageLine, "Port {0}: only your own network can join", "ポート{0}：同じネットワークの人だけ",
         "Port {0}: nur dein eigenes Netzwerk", "Port {0} : votre réseau seulement", "Puerto {0}: solo desde tu red",
         "Porta {0}: solo dalla tua rete")
HOD_TEXT(kOlRoom, kPageLine, "In the room: {0} of 6", "ルーム：{0}／6人", "Im Raum: {0} von 6", "Dans le salon : {0} sur 6",
         "En la sala: {0} de 6", "Nella stanza: {0} di 6")
HOD_TEXT(kOlSpacewar, kPageLine, "Steam shows this game as \"Spacewar\".", "Steamでは「Spacewar」と表示されます",
         "Steam nennt dieses Spiel \"Spacewar\".", "Steam appelle ce jeu \"Spacewar\".",
         "Steam llama a este juego \"Spacewar\".", "Steam chiama questo gioco \"Spacewar\".")
HOD_TEXT(kOlByStarter, kPageLine, "This start was chosen outside the game.", "この起動はゲームの外で選ばれました",
         "Dieser Start kam von außerhalb des Spiels.", "Ce démarrage vient de l'extérieur du jeu.",
         "Este inicio se eligió fuera del juego.", "Questo avvio è stato scelto fuori dal gioco.")
HOD_TEXT(kOlYou, kPageWay, "you", "自分", "du", "vous", "tú", "tu")
HOD_TEXT(kOlYouHost, kPageWay, "you, host", "自分、ホスト", "du, Host", "vous, hôte", "tú, anfitrión", "tu, host")
HOD_TEXT(kOlRelay, kPageWay, "Steam relay", "Steam中継", "Steam-Relais", "relais Steam", "relé de Steam", "relay Steam")
HOD_TEXT(kOlSteamDirect, kPageWay, "Steam direct", "Steam直接", "Steam direkt", "Steam direct", "Steam directo", "Steam diretto")
HOD_TEXT(kOlWayRelay, kPageWay, "relay", "中継", "Relais", "relais", "relé", "relay")
HOD_TEXT(kOlWayDirect, kPageWay, "direct", "直通", "direkt", "direct", "directo", "diretto")
HOD_TEXT(kOlViaHost, kPageWay, "via the host", "ホスト経由", "über den Host", "par l'hôte", "por el anfitrión", "tramite l'host")
HOD_TEXT(kOlGood, kPageWord, "Good", "良い", "Gut", "Bon", "Bien", "Buono")
HOD_TEXT(kOlFair, kPageWord, "Fair", "普通", "Mittel", "Moyen", "Regular", "Medio")
HOD_TEXT(kOlPoor, kPageWord, "Poor", "悪い", "Schlecht", "Mauvais", "Mala", "Scarso")
HOD_TEXT(kOlStar, kPageCode, "* from the next start", "*は次回の起動から", "* ab dem nächsten Start", "* au prochain démarrage",
         "* desde el próximo inicio", "* dal prossimo avvio")
HOD_TEXT(kOlRoomCode, kPageCode, "Room code: {0}", "ルームコード：{0}", "Raumcode: {0}", "Code du salon : {0}", "Código de sala: {0}",
         "Codice della stanza: {0}")
HOD_TEXT(kOlRoomNumber, kPageCode, "Room number: {0}", "ルーム番号：{0}", "Raumnummer: {0}", "Numéro du salon : {0}",
         "Número de sala: {0}", "Numero stanza: {0}")
HOD_TEXT(kOlDirectCode, kPageCode, "Direct code: {0}", "直通コード：{0}", "Code: {0}", "Code : {0}", "Código: {0}", "Codice: {0}")
HOD_TEXT(kOlUpper, kPageKey, "ABC", "ABC", "ABC", "ABC", "ABC", "ABC")
HOD_TEXT(kOlLower, kPageKey, "abc", "abc", "abc", "abc", "abc", "abc")
HOD_TEXT(kOlSigns, kPageKey, "-_.", "-_.", "-_.", "-_.", "-_.", "-_.")
HOD_TEXT(kWhoNotChanged, kNotice, "Steam did not change who can join your room.", "参加できる人をSteamが変更できませんでした",
         "Steam hat nicht geändert, wer beitreten kann.", "Steam n'a pas changé qui peut venir dans votre salon.",
         "Steam no cambió quién puede entrar en tu sala.", "Steam non ha cambiato chi può unirsi alla stanza.")

// ---- the Graphics page (graphics_page.cpp, ports/graphics_page_game.cpp)
HOD_TEXT(kGraphicsTitle, kTitle, "Graphics", "グラフィック", "Grafik", "Graphismes", "Gráficos", "Grafica")
HOD_TEXT(kMoreRows, kHint, "More rows", "ほかの項目", "Weitere Optionen", "Autres options", "Más opciones", "Altre opzioni")

HOD_TEXT(kFrameRate, kLabel, "Frame rate", "フレームレート", "Bildrate", "Images/seconde", "Fotogramas/s", "Fotogrammi/s")
HOD_TEXT(kFrameRateHelp, kHelp, "How many frames a second the game runs at. The game keeps its speed at each.",
         "１秒間の描画回数です。ゲームの速さは変わりません", "Bilder pro Sekunde. Das Spieltempo bleibt immer gleich.",
         "Nombre d'images par seconde. La vitesse du jeu ne change pas.",
         "Fotogramas por segundo. La velocidad del juego no cambia.",
         "Fotogrammi al secondo. La velocità del gioco non cambia.")
HOD_TEXT(kVsync, kLabel, "VSync", "垂直同期", "VSync", "VSync", "VSync", "VSync")
HOD_TEXT(kVsyncHelp, kHelp, "Wait for the display's refresh when showing a frame (no tearing).",
         "画面の更新に合わせて表示し、映像のずれを防ぎます", "Wartet auf den Bildschirm, damit das Bild nicht zerreißt.",
         "Attend l'écran avant chaque image (pas d'image coupée).",
         "Espera a la pantalla antes de cada imagen (sin cortes).",
         "Attende lo schermo prima di ogni immagine (niente tagli).")
HOD_TEXT(kUpscale, kLabel, "Upscaling", "拡大方法", "Vergrößerung", "Agrandissement", "Ampliación", "Ingrandimento")
HOD_TEXT(kUpscaleHelp, kHelp, "How the picture is scaled to the window. FSR 1 is AMD's upscaler.",
         "映像を拡大する方法です。FSR 1はAMDの技術です", "So wird das Bild vergrößert. FSR 1 ist von AMD.",
         "Méthode pour agrandir l'image. FSR 1 vient d'AMD.", "Cómo se amplía la imagen. FSR 1 es de AMD.",
         "Come viene ingrandita l'immagine. FSR 1 è di AMD.")
HOD_TEXT(kSharpness, kLabel, "FSR sharpness", "FSRの鮮明さ", "FSR-Schärfe", "Netteté FSR", "Nitidez FSR", "Nitidezza FSR")
HOD_TEXT(kSharpnessHelp, kHelp, "How strongly FSR 1 sharpens the picture (10 is sharpest).",
         "FSR 1で映像をくっきりさせる強さです（最大10）", "Wie stark FSR 1 das Bild schärft (10 ist am schärfsten).",
         "Force de la netteté de FSR 1 (10 : la plus nette).", "Cuánta nitidez añade FSR 1 (10 es la máxima).",
         "Quanta nitidezza aggiunge FSR 1 (10 è la massima).")
HOD_TEXT(kScaling, kLabel, "Scaling", "表示サイズ", "Bildgröße", "Taille de l'image", "Tamaño imagen", "Dimensioni")
HOD_TEXT(kScalingHelp, kHelp, "Fit: black bars. Integer: whole multiples, crisp. Stretch: fills the window.",
         "全体表示：黒帯あり　整数倍：くっきり　引き伸ばし：画面いっぱい",
         "Einpassen: Balken. Ganzzahlig: gestochen scharf. Strecken: füllt alles.",
         "Ajuster : bandes noires. Entier : très net. Étirer : remplit la fenêtre.",
         "Ajustar: franjas negras. Entero: muy nítido. Estirar: llena la ventana.",
         "Adatta: bande nere. Intero: molto nitido. Allunga: riempie la finestra.")
HOD_TEXT(kSprites, kLabel, "Sprite filtering", "ドット絵の補間", "Sprite-Filter", "Filtre des sprites", "Filtro de sprites",
         "Filtro sprite")
HOD_TEXT(kSpritesHelp, kHelp, "Game keeps the game's own filtering; Nearest gives crisp pixels.",
         "標準：元のまま　ニアレスト：ドットがくっきり", "Spiel: wie im Original. Pixel: gestochen scharfe Pixel.",
         "Jeu : comme l'original. Pixels : pixels bien nets.", "Juego: como el original. Píxeles: píxeles nítidos.",
         "Gioco: come l'originale. Pixel: pixel nitidi.")
HOD_TEXT(kShape, kLabel, "Picture shape", "画面の形", "Bildformat", "Format d'image", "Formato", "Formato")
HOD_TEXT(kShapeHelp, kHelp, "More or less world, not stretched. Auto: window's shape.",
         "見える範囲が変わります。自動：ウィンドウに合わせます", "Zeigt mehr oder weniger Welt. Auto: wie das Fenster.",
         "Montre plus ou moins du niveau. Auto : comme la fenêtre.", "Muestra más o menos fase. Auto: como la ventana.",
         "Mostra più o meno livello. Auto: come la finestra.")
HOD_TEXT(kHudPlacement, kLabel, "HUD position", "HUDの位置", "HUD-Position", "Position du HUD", "Posición del HUD",
         "Posizione HUD")
HOD_TEXT(kHudPlacementHelp, kHelp, "Stage HUD on wide or tall pictures: edges or middle.",
         "横長や縦長の画面でのHUDの位置です", "HUD bei breitem oder hohem Bild: Rand oder Mitte.",
         "HUD sur une image large ou haute : bords ou centre.", "HUD en imágenes anchas o altas: bordes o centro.",
         "HUD con immagini larghe o alte: bordi o centro.")
HOD_TEXT(kCamera, kLabel, "Screen camera", "画面のカメラ", "Kamera im Bild", "Caméra d'écran", "Cámara", "Fotocamera")
HOD_TEXT(kCameraHelp, kHelp, "Black bars beside the phone's camera, or picture behind.",
         "カメラの横に黒帯を置くか、全画面に表示します", "Handy: Balken neben der Kamera oder Bild dahinter.",
         "Bandes noires à côté de la caméra, ou image derrière.", "Franjas junto a la cámara o imagen detrás.",
         "Bande nere accanto alla fotocamera o immagine dietro.")
HOD_TEXT(kCameraBars, kValue, "Black bars", "黒帯", "Balken", "Bandes", "Franjas", "Bande")
HOD_TEXT(kCameraBehind, kValue, "Behind", "全画面", "Dahinter", "Derrière", "Detrás", "Dietro")
HOD_TEXT(kInternal, kLabel, "Internal resolution", "内部解像度", "Interne Auflösung", "Résolution interne",
         "Resolución interna", "Risoluz. interna")
HOD_TEXT(kInternalHelp, kHelp, "How sharply the game draws before scaling.", "拡大する前の描画の細かさです",
         "Wie fein das Spiel vor dem Vergrößern zeichnet.", "Finesse du dessin avant l'agrandissement.",
         "Detalle del dibujo antes de ampliarlo.", "Dettaglio del disegno prima di ingrandirlo.")
HOD_TEXT(kAntiAlias, kLabel, "Anti-aliasing", "輪郭の補正", "Kantenglättung", "Anticrénelage", "Suavizado", "Antialiasing")
HOD_TEXT(kAntiAliasHelp, kHelp, "Smooths edges (FXAA).", "輪郭をなめらかにします（FXAA）", "Glättet Kanten (FXAA).",
         "Adoucit les contours (FXAA).", "Suaviza los bordes (FXAA).", "Ammorbidisce i bordi (FXAA).")
HOD_TEXT(kTextureColors, kLabel, "Texture colors", "テクスチャの色", "Texturfarben", "Couleurs textures", "Color de texturas",
         "Colori texture")
HOD_TEXT(kTextureColorsHelp, kHelp, "Exact: about 160 MB more video memory, hardly visible.",
         "正確：映像メモリを約160MB多く使います。差はわずかです", "Genau: etwa 160 MB mehr Grafikspeicher, kaum sichtbar.",
         "Exact : env. 160 Mo de mémoire vidéo en plus, peu visible.",
         "Exacto: unos 160 MB más de memoria gráfica, apenas se nota.",
         "Esatto: circa 160 MB in più di memoria video, poco visibile.")
HOD_TEXT(kGraphicsApi, kLabel, "Graphics API", "描画方式", "Grafik-API", "API graphique", "API gráfica", "API grafica")
HOD_TEXT(kGraphicsApiHelp, kHelp, "What draws the game. Back to Direct3D 12 if Vulkan fails.",
         "ゲームの描画方式です。Vulkanが使えないときはDirect3D 12になります", "Zeichnet das Spiel. Versagt Vulkan, läuft Direct3D 12.",
         "Dessine le jeu. Direct3D 12 si Vulkan échoue.", "Dibuja el juego. Direct3D 12 si Vulkan falla.",
         "Disegna il gioco. Direct3D 12 se Vulkan non funziona.")
HOD_TEXT(kVulkanFailedHelp, kHelp, "Vulkan failed: Direct3D 12 is used. Choose Vulkan again to retry it.",
         "Vulkanを使えないためDirect3D 12を使用中です。選び直すと再び試します",
         "Vulkan hat versagt: Direct3D 12 läuft. Wähle Vulkan erneut, um es zu testen.",
         "Vulkan a échoué : Direct3D 12 est utilisé. Choisissez Vulkan pour réessayer.",
         "Vulkan ha fallado: se usa Direct3D 12. Elige Vulkan de nuevo para reintentarlo.",
         "Vulkan non funziona: si usa Direct3D 12. Scegli di nuovo Vulkan per riprovare.")
HOD_TEXT(kDisplay, kLabel, "Display mode", "表示モード", "Anzeigemodus", "Affichage", "Modo de pantalla", "Modalità schermo")
HOD_TEXT(kDisplayHelp, kHelp, "Window, borderless fullscreen or exclusive fullscreen.",
         "ウィンドウ、枠なし全画面、全画面から選びます", "Fenster, randloses Vollbild oder echtes Vollbild.",
         "Fenêtre, plein écran sans bordure ou plein écran exclusif.",
         "Ventana, pantalla completa sin bordes o exclusiva.", "Finestra, schermo intero senza bordi o esclusivo.")
HOD_TEXT(kWindowSize, kLabel, "Window size", "ウィンドウサイズ", "Fenstergröße", "Taille de fenêtre", "Tamaño ventana",
         "Dim. finestra")
HOD_TEXT(kWindowSizeHelp, kHelp, "The window's size (and the fullscreen mode's). Auto uses the game's size.",
         "ウィンドウと全画面のサイズです。自動：ゲームのサイズ", "Größe von Fenster und Vollbild. Auto: Größe des Spiels.",
         "Taille de la fenêtre et du plein écran. Auto : celle du jeu.",
         "Tamaño de la ventana y la pantalla completa. Auto: el del juego.",
         "Dimensioni di finestra e schermo intero. Auto: quelle del gioco.")
HOD_TEXT(kFarSprites, kLabel, "Skip far sprites", "画面外を省く", "Fernes weglassen", "Ignorer le lointain", "Omitir lo lejano",
         "Salta i lontani")
HOD_TEXT(kFarSpritesHelp, kHelp, "Leaves out sprites far off screen: faster with very many enemies.",
         "画面から遠い絵を省きます。敵がとても多いと速くなります", "Lässt weit entfernte Sprites weg: schneller bei sehr vielen Gegnern.",
         "Ignore les sprites loin de l'écran : plus rapide avec beaucoup d'ennemis.",
         "Omite los sprites lejos de la pantalla: más rápido con muchos enemigos.",
         "Salta gli sprite lontani dallo schermo: più veloce con molti nemici.")
HOD_TEXT(kShowFps, kLabel, "Show FPS", "FPSを表示", "FPS anzeigen", "Afficher les FPS", "Mostrar FPS", "Mostra FPS")
HOD_TEXT(kShowFpsHelp, kHelp, "The frame rate counter in the corner (also F2).", "画面のすみにFPSを表示します（F2でも変更）",
         "Zeigt die Bildrate in der Ecke (auch mit F2).", "Affiche les images par seconde dans le coin (aussi F2).",
         "Muestra los fotogramas por segundo en la esquina (también F2).",
         "Mostra i fotogrammi al secondo nell'angolo (anche F2).")

// its values (30 FPS, 16:9, 2x, FSR 1, FXAA and window sizes are the same in every language)
HOD_TEXT(kOff, kValue, "Off", "OFF", "Aus", "Sans", "No", "Off")
HOD_TEXT(kOn, kValue, "On", "ON", "Ein", "Avec", "Sí", "On")
HOD_TEXT(kAuto, kValue, "Auto", "自動", "Auto", "Auto", "Auto", "Auto")
HOD_TEXT(kBilinear, kValue, "Bilinear", "バイリニア", "Bilinear", "Bilinéaire", "Bilineal", "Bilineare")
HOD_TEXT(kNearest, kValue, "Nearest", "ニアレスト", "Pixel", "Pixels", "Píxeles", "Pixel")
HOD_TEXT(kSharpBilinear, kValue, "Sharp bilinear", "シャープ", "Scharf", "Net", "Nítido", "Nitido")
HOD_TEXT(kFit, kValue, "Fit", "全体表示", "Einpassen", "Ajuster", "Ajustar", "Adatta")
HOD_TEXT(kInteger, kValue, "Integer", "整数倍", "Ganzzahlig", "Entier", "Entero", "Intero")
HOD_TEXT(kStretch, kValue, "Stretch", "引き伸ばし", "Strecken", "Étirer", "Estirar", "Allunga")
HOD_TEXT(kGameFilter, kValue, "Game", "標準", "Spiel", "Jeu", "Juego", "Gioco")
HOD_TEXT(kExact, kValue, "Exact", "正確", "Genau", "Exact", "Exacto", "Esatto")
HOD_TEXT(kEconomy, kValue, "Economy", "省メモリ", "Sparsam", "Économe", "Ahorro", "Risparmio")
HOD_TEXT(kEdges, kValue, "Edges", "端", "Rand", "Bords", "Bordes", "Bordi")
HOD_TEXT(kMiddle, kValue, "Middle", "中央", "Mitte", "Centre", "Centro", "Centro")
HOD_TEXT(kWindow, kValue, "Window", "ウィンドウ", "Fenster", "Fenêtre", "Ventana", "Finestra")
HOD_TEXT(kBorderless, kValue, "Borderless", "枠なし", "Randlos", "Sans bordure", "Sin bordes", "Senza bordi")
HOD_TEXT(kFullscreen, kValue, "Fullscreen", "全画面", "Vollbild", "Plein écran", "Exclusiva", "Esclusivo")
HOD_TEXT(kUnlimited, kValue, "Unlimited", "無制限", "Unbegrenzt", "Illimité", "Sin límite", "Illimitato")
HOD_TEXT(kVulkanFailed, kValue, "Vulkan failed", "Vulkan失敗", "Vulkan: nein", "Sans Vulkan", "Vulkan: no", "Vulkan: no")
HOD_TEXT(kHeldOnline, kLocked, "(online)", "(通信中)", "(online)", "(en ligne)", "(online)", "(online)")
HOD_TEXT(kHeld, kLocked, "(locked)", "(固定)", "(gesperrt)", "(bloqué)", "(fijo)", "(bloccato)")

// its other help lines
HOD_TEXT(kAfterRestart, kHelp, "(* after restart)", "（* 再起動後）", "(* nach Neustart)", "(* après redémarrage)",
         "(* al reiniciar)", "(* dopo il riavvio)")
HOD_TEXT(kKeepDisplay, kHelp, "Keep this display setting? A: keep  B: undo  ({0})", "この設定にしますか？　A：はい　B：元に戻す　({0})",
         "Diese Anzeige behalten? A: behalten  B: rückgängig  ({0})",
         "Garder cet affichage ? A : garder  B : annuler  ({0})",
         "¿Mantener esta pantalla? A: mantener  B: deshacer  ({0})",
         "Mantenere questo schermo? A: mantieni  B: annulla  ({0})")
HOD_TEXT(kOnlineRate, kHelp, "Online play runs at 60 FPS.", "オンラインプレイは60 FPSです", "Online läuft das Spiel mit 60 FPS.",
         "En ligne, le jeu tourne à 60 FPS.", "Online, el juego va a 60 FPS.", "Online il gioco va a 60 FPS.")
HOD_TEXT(kHeldElsewhere, kHelp, "This setting is held elsewhere.", "現在は変更できません",
         "Das kannst du momentan nicht ändern.", "Impossible de changer actuellement.",
         "Ahora mismo no puedes modificarlo.", "Impossibile modificarlo in questo momento.")
HOD_TEXT(kNotChanged, kHelp, "Not changed: {0}", "変更できませんでした：{0}", "Nicht geändert: {0}", "Non modifié : {0}",
         "No se ha cambiado: {0}", "Non modificato: {0}")
HOD_TEXT(kNotUndone, kHelp, "Not undone: {0}", "元に戻せませんでした：{0}", "Nicht rückgängig: {0}", "Non annulé : {0}",
         "No se ha deshecho: {0}", "Non annullato: {0}")

// ---- Controller Settings: OpenHoD's row (ports/controls_page.cpp)
HOD_TEXT(kNextSkillSet, kControlsRow, "Next skill set", "次のスキルセット", "Nächste Fähigk.", "Comp. suivantes",
         "Habil. siguientes", "Abilità success.")

// ---- the F6 prompt and the hotkeys (ui_overlays.cpp)
HOD_TEXT(kF6Title, kNotice, "OpenHoD settings (F6)", "OpenHoDの設定（F6）", "OpenHoD-Einstellungen (F6)", "Paramètres d'OpenHoD (F6)",
         "Configuración de OpenHoD (F6)", "Impostazioni di OpenHoD (F6)")
HOD_TEXT(kF6Body, kNotice,
         "Graphics settings are in the game's menu: Help & Options -> Settings -> Graphics (from the title, or START in a "
         "stage).\nHotkeys: F2 FPS counter, F7 30/60 FPS, F11 fullscreen.\nControls, saves, mods and online play are set in "
         "HoD Tools (Mod Loader) before the game starts.",
         "グラフィックの設定はゲームのメニューにあります：遊び方＆オプション → 設定 → グラフィック（タイトル、またはステージ中のSTART）。\n"
         "キー：F2 FPS表示、F7 30/60 FPS、F11 全画面。\n操作、セーブ、MOD、オンラインプレイは、ゲームを始める前にHoD Tools（Mod Loader）で設定します。",
         "Die Grafik stellst du im Spielmenü ein: Hilfe und Optionen -> Einstellungen -> Grafik (vom Titelbildschirm oder mit "
         "START in einer Stage).\nTasten: F2 FPS-Anzeige, F7 30/60 FPS, F11 Vollbild.\nSteuerung, Speicherdaten, Mods und "
         "Online-Spiele stellst du vor dem Start in HoD Tools (Mod Loader) ein.",
         "Les graphismes se règlent dans le menu du jeu : Aide et options -> Paramètres -> Graphismes (depuis l'écran titre, ou "
         "START dans un niveau).\nTouches : F2 affichage des FPS, F7 30/60 FPS, F11 plein écran.\nLes commandes, les "
         "sauvegardes, les mods et le jeu en ligne se règlent dans HoD Tools (Mod Loader) avant de lancer le jeu.",
         "Los gráficos se configuran en el menú del juego: Ayuda y opciones -> Configuración -> Gráficos (desde la pantalla del "
         "título o con START en una fase).\nTeclas: F2 contador de FPS, F7 30/60 FPS, F11 pantalla completa.\nLos controles, "
         "los datos guardados, los mods y el juego online se configuran en HoD Tools (Mod Loader) antes de empezar.",
         "La grafica si imposta nel menu del gioco: Guida e opzioni -> Impostazioni -> Grafica (dal menu del titolo o con START "
         "in un livello).\nTasti: F2 contatore FPS, F7 30/60 FPS, F11 schermo intero.\nComandi, salvataggi, mod e gioco online "
         "si impostano in HoD Tools (Mod Loader) prima di avviare il gioco.")
HOD_TEXT(kF6Seen, kNotice, "Compendium: show enemies seen but not defeated: {0}", "モンスター図鑑：見ただけの敵も表示：{0}",
         "Monsterlexikon: gesehene, nicht besiegte Gegner zeigen: {0}",
         "Encyclopédie des monstres : montrer les ennemis vus mais pas vaincus : {0}",
         "Compendio de monstruos: mostrar enemigos vistos pero no vencidos: {0}",
         "Enciclopedia Mostri: mostra i nemici visti ma non sconfitti: {0}")
HOD_TEXT(kF6On, kNotice, "ON", "ON", "EIN", "OUI", "SÍ", "SÌ")
HOD_TEXT(kF6Off, kNotice, "OFF", "OFF", "AUS", "NON", "NO", "NO")
HOD_TEXT(kF6OpenTools, kNotice, "Open HoD Tools", "HoD Toolsを開く", "HoD Tools öffnen", "Ouvrir HoD Tools", "Abrir HoD Tools",
         "Apri HoD Tools")
HOD_TEXT(kF6Opening, kNotice, "HoD Tools is opening.", "HoD Toolsを開いています。", "HoD Tools wird geöffnet.",
         "HoD Tools s'ouvre.", "HoD Tools se está abriendo.", "HoD Tools si sta aprendo.")
HOD_TEXT(kF6Close, kNotice, "Close", "閉じる", "Schließen", "Fermer", "Cerrar", "Chiudi")
HOD_TEXT(kRateNow, kNotice, "Frame rate: {0} FPS", "フレームレート：{0} FPS", "Bildrate: {0} FPS", "Images par seconde : {0} FPS",
         "Fotogramas por segundo: {0} FPS", "Fotogrammi al secondo: {0} FPS")
HOD_TEXT(kRateHeld, kNotice, "Frame rate can't change now ({0})", "現在フレームレートは変更できません（{0}）",
         "Die Bildrate lässt sich gerade nicht ändern ({0})", "Impossible de changer les images par seconde actuellement ({0})",
         "Ahora mismo no puedes cambiar los fotogramas por segundo ({0})",
         "Impossibile modificare i fotogrammi al secondo in questo momento ({0})")

// ---- error boxes (harmonyrecomp_app.h)
HOD_TEXT(kNoDataTitle, kNotice, "Game data not found", "ゲームデータが見つかりません", "Spieldaten nicht gefunden",
         "Données du jeu introuvables", "No se encontraron los datos del juego", "Dati del gioco non trovati")
HOD_TEXT(kNoData, kNotice,
         "OpenHoD could not find the game's data. Start the game from HoD Tools (Mod Loader), or set game_root under [title] in "
         "OpenHoD.toml.",
         "ゲームデータが見つかりませんでした。HoD Tools（Mod Loader）からゲームを始めるか、OpenHoD.tomlの[title]でgame_rootを設定してください。",
         "OpenHoD hat die Spieldaten nicht gefunden. Starte das Spiel aus HoD Tools (Mod Loader) oder setze game_root unter "
         "[title] in OpenHoD.toml.",
         "OpenHoD n'a pas trouvé les données du jeu. Lancez le jeu depuis HoD Tools (Mod Loader), ou indiquez game_root sous "
         "[title] dans OpenHoD.toml.",
         "OpenHoD no ha encontrado los datos del juego. Inicia el juego desde HoD Tools (Mod Loader) o indica game_root en "
         "[title] en OpenHoD.toml.",
         "OpenHoD non ha trovato i dati del gioco. Avvia il gioco da HoD Tools (Mod Loader) o imposta game_root sotto [title] in "
         "OpenHoD.toml.")
HOD_TEXT(kNoDriverStarts, kNotice,
         "The game cannot start: the graphics driver of this computer does not work with it. Install the newest driver for your "
         "graphics card (from NVIDIA, AMD or Intel), restart the computer and start the game again.",
         "ゲームを開始できません。このコンピューターのグラフィックドライバーでは動きません。グラフィックカードの最新のドライバー（NVIDIA、AMD、Intel）を"
         "インストールし、コンピューターを再起動してから、もう一度ゲームを始めてください。",
         "Das Spiel kann nicht starten: Der Grafiktreiber dieses Computers funktioniert nicht damit. Installiere den neuesten "
         "Treiber für deine Grafikkarte (von NVIDIA, AMD oder Intel), starte den Computer neu und dann das Spiel noch einmal.",
         "Le jeu ne peut pas démarrer : le pilote graphique de cet ordinateur ne fonctionne pas avec lui. Installez le dernier "
         "pilote de votre carte graphique (de NVIDIA, AMD ou Intel), redémarrez l'ordinateur, puis relancez le jeu.",
         "El juego no puede iniciarse: el controlador gráfico de este ordenador no funciona con él. Instala el controlador más "
         "reciente de tu tarjeta gráfica (de NVIDIA, AMD o Intel), reinicia el ordenador y vuelve a iniciar el juego.",
         "Il gioco non può avviarsi: il driver grafico di questo computer non funziona con il gioco. Installa il driver più recente "
         "della tua scheda grafica (di NVIDIA, AMD o Intel), riavvia il computer e avvia di nuovo il gioco.")
HOD_TEXT(kScratchTitle, kNotice, "Scratch save", "セーブデータのコピー", "Kopie der Speicherdaten", "Copie de la sauvegarde",
         "Copia de los datos guardados", "Copia del salvataggio")
HOD_TEXT(kScratch, kNotice,
         "OpenHoD was asked to play on a copy of your save, and could not: {0}. The game does not start, so your own save is left "
         "untouched.",
         "セーブデータのコピーでゲームを始められませんでした：{0}。セーブデータを守るため、ゲームを始めません。",
         "OpenHoD sollte mit einer Kopie deiner Speicherdaten starten, konnte es aber nicht: {0}. Das Spiel startet nicht, deine "
         "Speicherdaten bleiben unverändert.",
         "OpenHoD devait jouer sur une copie de votre sauvegarde, mais n'a pas pu : {0}. Le jeu ne démarre pas, votre sauvegarde "
         "reste intacte.",
         "OpenHoD debía usar una copia de tus datos guardados y no ha podido: {0}. El juego no se inicia y tus datos guardados no "
         "cambian.",
         "OpenHoD doveva usare una copia del tuo salvataggio, ma non ha potuto: {0}. Il gioco non si avvia e il tuo salvataggio "
         "resta intatto.")

HOD_TEXT(kSettingsUnreadableTitle, kNotice, "Settings file not readable", "設定ファイルを読み込めません", "Einstellungsdatei nicht lesbar",
         "Fichier de paramètres illisible", "Archivo de configuración ilegible", "File delle impostazioni illeggibile")
HOD_TEXT(kSettingsUnreadable, kNotice,
         "The settings file can't be read, so none of it is used: {0}. The game starts with default settings and the default "
         "save folder ({1}), and changes made in the game are not saved. If you keep your saves in another folder, close the game and "
         "correct the file first. A folder in the file needs 'single quotes' or doubled backslashes.",
         "設定ファイルを読み込めないため、使用しません：{0}。ゲームは初期設定と標準のセーブフォルダー（{1}）で始まり、ゲーム中の変更は保存されません。別のフォルダーにセーブしている場合は、先にゲームを終了してファイルを直してください。フォルダーは'単一引用符'で囲むか、\\\\のように二重にします。",
         "Die Einstellungsdatei ist nicht lesbar und wird nicht verwendet: {0}. Das Spiel startet mit den "
         "Standardeinstellungen und dem Standardordner für Speicherdaten ({1}); Änderungen im Spiel werden nicht gespeichert. Liegen "
         "deine Speicherdaten woanders, schließe das Spiel und berichtige zuerst die Datei. Ordner brauchen 'einfache "
         "Anführungszeichen' oder doppelte Backslashes.",
         "Le fichier de paramètres est illisible et n'est pas utilisé : {0}. Le jeu démarre avec les paramètres et le dossier de "
         "sauvegarde par défaut ({1}), et les changements faits dans le jeu ne sont pas sauvegardés. Si vos sauvegardes sont ailleurs, "
         "fermez le jeu et corrigez d'abord le fichier. Un dossier s'écrit entre 'apostrophes' ou avec des barres obliques inverses "
         "doublées.",
         "El archivo de configuración no se puede leer y no se usa: {0}. El juego empieza con la configuración y la carpeta de guardado "
         "predeterminadas ({1}), y los cambios hechos en el juego no se guardan. Si guardas en otra carpeta, cierra el juego y corrige "
         "antes el archivo. Una carpeta va entre 'comillas simples' o con barras invertidas dobles.",
         "Il file delle impostazioni è illeggibile e non viene usato: {0}. Il gioco parte con le impostazioni e la cartella dei "
         "salvataggi predefinite ({1}), e le modifiche fatte nel gioco non vengono salvate. Se salvi in un'altra cartella, chiudi il "
         "gioco e correggi prima il file. Una cartella va tra 'virgolette singole' o con barre rovesciate doppie.")
HOD_TEXT(kSavesElsewhereTitle, kNotice, "Where your saves are", "セーブデータの場所", "Wo deine Speicherdaten sind",
         "Où sont vos sauvegardes", "Dónde están tus datos guardados", "Dove sono i tuoi salvataggi")
HOD_TEXT(kSavesElsewhere, kNotice,
         "OpenHoD can't write in its own folder ({0}), so your saves go to {1}. Saves that are already in the first folder stay "
         "there and are not used now. To keep your saves beside the game, close it, move OpenHoD's folder to a place you can "
         "write in, such as D:\\Games (not Program Files), and copy what is in {1} into the folder \"user\" there. Without the copy "
         "they go on being used from {1}.",
         "OpenHoDは自分のフォルダー（{0}）に書き込めないため、セーブデータを{1}に保存します。最初のフォルダーにあるセーブデータはそのまま残り、今は使われません。ゲームのそばに保存するには、ゲームを終了し、OpenHoDのフォルダーをD:\\Gamesなど書き込める場所に移し（Program Files以外）、{1}の中身をそこの「user」フォルダーにコピーしてください。コピーしなければ、引き続き{1}のデータを使います。",
         "OpenHoD kann nicht in seinen eigenen Ordner schreiben ({0}), deshalb liegen deine Speicherdaten in {1}. Speicherdaten, "
         "die schon im ersten Ordner liegen, bleiben dort und werden gerade nicht benutzt. Sollen sie beim Spiel liegen, schließe "
         "es, verschiebe den Ordner von OpenHoD an einen Ort, an dem du schreiben darfst, etwa D:\\Games (nicht Program Files), und "
         "kopiere den Inhalt von {1} dort in den Ordner \"user\". Ohne die Kopie werden sie weiter aus {1} benutzt.",
         "OpenHoD ne peut pas écrire dans son propre dossier ({0}) : vos sauvegardes vont dans {1}. Celles qui sont déjà dans le "
         "premier dossier y restent et ne sont pas utilisées pour l'instant. Pour les garder à côté du jeu, fermez-le, déplacez le "
         "dossier d'OpenHoD là où vous pouvez écrire, par exemple D:\\Games (pas Program Files), et copiez le contenu de {1} dans son "
         "dossier \"user\". Sans cette copie, elles restent utilisées depuis {1}.",
         "OpenHoD no puede escribir en su propia carpeta ({0}), así que tus datos guardados van a {1}. Los que ya están en la primera "
         "carpeta se quedan allí y ahora no se usan. Para tenerlos junto al juego, ciérralo, mueve la carpeta de OpenHoD a un "
         "sitio donde puedas escribir, como D:\\Games (no Program Files), y copia el contenido de {1} en su carpeta \"user\". Sin la "
         "copia se siguen usando desde {1}.",
         "OpenHoD non può scrivere nella sua cartella ({0}), quindi i tuoi salvataggi vanno in {1}. Quelli già nella prima cartella "
         "restano lì e per ora non vengono usati. Per tenerli accanto al gioco, chiudilo, sposta la cartella di OpenHoD dove puoi "
         "scrivere, per esempio D:\\Games (non Program Files), e copia il contenuto di {1} nella sua cartella \"user\". Senza la copia "
         "continuano a essere usati da {1}.")
HOD_TEXT(kSavesElsewhereNotice, kNotice, "OpenHoD can't write in its own folder: your saves are in {0}.",
         "OpenHoDは自分のフォルダーに書き込めません。セーブデータは{0}にあります。",
         "OpenHoD kann nicht in seinen eigenen Ordner schreiben: Deine Speicherdaten sind in {0}.",
         "OpenHoD ne peut pas écrire dans son propre dossier : vos sauvegardes sont dans {0}.",
         "OpenHoD no puede escribir en su propia carpeta: tus datos guardados están en {0}.",
         "OpenHoD non può scrivere nella sua cartella: i tuoi salvataggi sono in {0}.")
HOD_TEXT(kSavesBack, kNotice,
         "Your saves are beside the game again, in {0}. The saves from the time when OpenHoD could not write there are still in {1}. "
         "To use those, set \"Saves\" to Documents in HoD Tools' Game settings.",
         "セーブデータは再びゲームのそば（{0}）に保存されます。書き込めなかった間のセーブデータは{1}に残っています。それを使うには、HoD Toolsのゲーム設定で「Saves」をDocumentsにしてください。",
         "Deine Speicherdaten liegen wieder beim Spiel, in {0}. Die aus der Zeit, als OpenHoD dort nicht schreiben konnte, sind noch "
         "in {1}. Willst du diese benutzen, stelle in den Spieleinstellungen von HoD Tools \"Saves\" auf Documents.",
         "Vos sauvegardes sont de nouveau à côté du jeu, dans {0}. Celles du temps où OpenHoD ne pouvait pas y écrire sont toujours dans "
         "{1}. Pour les utiliser, réglez \"Saves\" sur Documents dans les paramètres du jeu de HoD Tools.",
         "Tus datos guardados vuelven a estar junto al juego, en {0}. Los de cuando OpenHoD no podía escribir allí siguen en {1}. "
         "Para usarlos, pon \"Saves\" en Documents en los ajustes del juego de HoD Tools.",
         "I tuoi salvataggi sono di nuovo accanto al gioco, in {0}. Quelli di quando OpenHoD non poteva scrivere lì sono ancora in {1}. "
         "Per usarli, imposta \"Saves\" su Documents nelle impostazioni del gioco di HoD Tools.")
HOD_TEXT(kSettingsNotSaved, kNotice, "Settings could not be saved: OpenHoD.toml can't be written or read.",
         "設定を保存できませんでした：OpenHoD.tomlを読み書きできません。",
         "Die Einstellungen konnten nicht gespeichert werden: OpenHoD.toml lässt sich nicht schreiben oder lesen.",
         "Impossible de sauvegarder les paramètres : OpenHoD.toml ne peut pas être écrit ou lu.",
         "No se ha podido guardar la configuración: no se puede escribir o leer OpenHoD.toml.",
         "Impossibile salvare le impostazioni: OpenHoD.toml non può essere scritto o letto.")
HOD_TEXT(kSaveOff, kNotice, "Saving is off: OpenHoD can't read all of this save ({0}). It stays as it is on disk.",
         "セーブできません：OpenHoDはこのセーブデータをすべて読み込めません（{0}）。データはそのまま残ります。",
         "Speichern ist aus: OpenHoD kann diese Speicherdaten nicht ganz lesen ({0}). Sie bleiben unverändert erhalten.",
         "La sauvegarde est désactivée : OpenHoD ne peut pas lire toutes ces données ({0}). Elles restent telles quelles sur le disque.",
         "No se puede guardar: OpenHoD no puede leer todos estos datos guardados ({0}). Se quedan como están en el disco.",
         "Salvataggio disattivato: OpenHoD non può leggere tutti questi dati ({0}). Restano come sono sul disco.")
HOD_TEXT(kSaveConverted, kNotice, "Your save from the older game was converted for OpenHoD. A copy of the old save is kept in {0}.",
         "以前のバージョンのゲームのセーブデータをOpenHoD用に変換しました。元のデータのコピーは{0}にあります。",
         "Deine Speicherdaten vom älteren Spiel wurden für OpenHoD umgewandelt. Eine Kopie der alten Daten liegt in {0}.",
         "Votre sauvegarde de l'ancienne version du jeu a été convertie pour OpenHoD. Une copie de l'ancienne est gardée dans {0}.",
         "Tus datos guardados del juego antiguo se han convertido para OpenHoD. Hay una copia de los antiguos en {0}.",
         "Il salvataggio della vecchia versione del gioco è stato convertito per OpenHoD. Una copia di quello vecchio è in {0}.")
HOD_TEXT(kSaveOldNumbers, kNotice,
         "Saving is off: this save is from the older game, and OpenHoD can't tell for sure which mods its things belong to. Start the "
         "game once with HoD Tools' Mod Loader on a PC: it converts the save. The save stays as it is on disk.",
         "セーブできません：以前のバージョンのゲームのセーブデータで、どのMODのものか確実に判別できないデータがあります。PCでHoD ToolsのMod "
         "Loaderからゲームを一度起動すると、データが変換されます。セーブデータはそのまま残ります。",
         "Speichern ist aus: Diese Speicherdaten sind vom älteren Spiel, und OpenHoD kann nicht sicher erkennen, zu welchen Mods ihr "
         "Inhalt gehört. Starte das Spiel einmal mit dem Mod Loader der HoD Tools auf einem PC, er wandelt sie um. Die Speicherdaten "
         "bleiben unverändert erhalten.",
         "La sauvegarde est désactivée : ces données viennent de l'ancienne version du jeu, et OpenHoD ne peut pas savoir avec certitude à "
         "quels mods appartient leur contenu. Lancez une fois le jeu avec le Mod Loader de HoD Tools sur un PC : il les convertit. "
         "Elles restent telles quelles sur le disque.",
         "No se puede guardar: estos datos guardados son del juego antiguo y OpenHoD no puede saber con seguridad a qué mods pertenece "
         "su contenido. Inicia el juego una vez con el Mod Loader de HoD Tools en un PC: los convierte. Se quedan como están en el "
         "disco.",
         "Salvataggio disattivato: questi dati sono della vecchia versione del gioco e OpenHoD non può sapere con certezza a quali mod "
         "appartiene il loro contenuto. Avvia il gioco una volta con il Mod Loader di HoD Tools su un PC: li converte. Restano come "
         "sono sul disco.")
HOD_TEXT(kSaveModsDamaged, kNotice,
         "This save's mod data is damaged and could not be loaded. A copy of the file was kept beside it ({0}).",
         "このセーブデータのMOD情報が破損していて、読み込めませんでした。ファイルのコピーを同じ場所に残しました（{0}）。",
         "Die Mod-Daten dieser Speicherdaten sind beschädigt und konnten nicht geladen werden. Eine Kopie der Datei liegt daneben ({0}).",
         "Les données de mods de cette sauvegarde sont corrompues et n'ont pas pu être chargées. Une copie du fichier a été gardée à côté "
         "({0}).",
         "Los datos de mods de esta partida guardada están dañados y no se han podido cargar. Hay una copia del archivo al lado ({0}).",
         "I dati delle mod di questo salvataggio sono rovinati e non è stato possibile caricarli. Una copia del file è stata tenuta "
         "accanto ({0}).")
HOD_TEXT(kSaveOther, kNotice,
         "Another game or program changed this save in the meantime. That version was kept beside it ({0}).",
         "このセーブデータは、別のゲームやプログラムによって変更されていました。その内容を同じ場所に残しました（{0}）。",
         "Ein anderes Spiel oder Programm hat diese Speicherdaten inzwischen geändert. Diese Fassung liegt daneben ({0}).",
         "Un autre jeu ou programme a modifié cette sauvegarde entre-temps. Cette version a été gardée à côté ({0}).",
         "Otro juego o programa ha cambiado esta partida guardada mientras tanto. Esa versión se ha guardado al lado ({0}).",
         "Nel frattempo un altro gioco o programma ha modificato questo salvataggio. Quella versione è stata tenuta accanto ({0}).")
HOD_TEXT(kSaveFailed, kNotice, "The game could not be saved (is the disk full?). Your last save is still there.",
         "セーブできませんでした（空き容量が足りない可能性があります）。前回のセーブデータは残っています。",
         "Speichern nicht möglich (ist der Datenträger voll?). Deine letzten Speicherdaten sind noch da.",
         "Sauvegarde impossible (le disque est-il plein ?). Votre dernière sauvegarde est toujours là.",
         "No se ha podido guardar (¿está lleno el disco?). Tus últimos datos guardados siguen ahí.",
         "Impossibile salvare (il disco è pieno?). Il tuo ultimo salvataggio c'è ancora.")
HOD_TEXT(kVulkanCannotStart, kNotice, "Vulkan could not start: the game uses Direct3D 12 this time",
         "Vulkanを開始できませんでした。今回はDirect3D 12を使います", "Vulkan konnte nicht starten: Das Spiel nutzt diesmal Direct3D 12",
         "Vulkan n'a pas pu démarrer : le jeu utilise Direct3D 12 cette fois", "Vulkan no ha podido iniciarse: esta vez el juego usa Direct3D 12",
         "Impossibile avviare Vulkan: questa volta il gioco usa Direct3D 12")
HOD_TEXT(kD3D12CannotStart, kNotice, "Direct3D 12 could not start on this PC: the game uses Vulkan",
         "このPCではDirect3D 12を開始できませんでした。Vulkanを使います", "Direct3D 12 konnte auf diesem PC nicht starten: Das Spiel nutzt Vulkan",
         "Direct3D 12 n'a pas pu démarrer sur ce PC : le jeu utilise Vulkan", "Direct3D 12 no ha podido iniciarse en este PC: el juego usa Vulkan",
         "Impossibile avviare Direct3D 12 su questo PC: il gioco usa Vulkan")
HOD_TEXT(kVulkanFailedStarts, kNotice, "The game ended early twice with Vulkan: it uses Direct3D 12 now. {0} has the way back",
         "Vulkanでゲームが２回途中で終了したため、Direct3D 12を使います。{0}で元に戻せます",
         "Das Spiel ist mit Vulkan zweimal früh beendet worden und nutzt jetzt Direct3D 12. Zurück geht es unter {0}",
         "Le jeu s'est arrêté deux fois trop tôt avec Vulkan : il utilise maintenant Direct3D 12. Pour revenir : {0}",
         "El juego se ha cerrado dos veces con Vulkan y ahora usa Direct3D 12. Puedes volver en {0}",
         "Il gioco si è chiuso due volte con Vulkan e ora usa Direct3D 12. Puoi tornare indietro in {0}")
HOD_TEXT(kVulkanLostCard, kNotice, "Vulkan lost the graphics card last time: the game uses Direct3D 12 now. {0} has the way back",
         "前回Vulkanでグラフィックカードとの接続が切れたため、Direct3D 12を使います。{0}で元に戻せます",
         "Vulkan hat zuletzt die Grafikkarte verloren: Das Spiel nutzt jetzt Direct3D 12. Zurück geht es unter {0}",
         "Vulkan a perdu la carte graphique la dernière fois : le jeu utilise maintenant Direct3D 12. Pour revenir : {0}",
         "Vulkan perdió la tarjeta gráfica la última vez: ahora el juego usa Direct3D 12. Puedes volver en {0}",
         "L'ultima volta Vulkan ha perso la scheda grafica: ora il gioco usa Direct3D 12. Puoi tornare indietro in {0}")
HOD_TEXT(kGraphicsPath, kNotice, "Settings > Graphics", "設定＞グラフィック", "Einstellungen > Grafik", "Paramètres > Graphismes",
         "Configuración > Gráficos", "Impostazioni > Grafica")

// ---- mods and characters
HOD_TEXT(kIdConflict, kNotice, "Two mods use the same ID: {0} is used, {1} is not.", "２つのMODが同じIDを使っています：{0}を使い、{1}は使いません。",
         "Zwei Mods nutzen dieselbe ID: {0} wird verwendet, {1} nicht.",
         "Deux mods utilisent le même ID : {0} est utilisé, pas {1}.", "Dos mods usan el mismo ID: se usa {0}, pero no {1}.",
         "Due mod usano lo stesso ID: viene usato {0}, non {1}.")
HOD_TEXT(kIdTwoNames, kNotice, "Two enemies have the same ID: {0} and {1}. Both work, and their kills are counted together.",
         "２体の敵が同じIDを使っています：{0}と{1}。どちらも使えますが、倒した数は合計されます。",
         "Zwei Gegner haben dieselbe ID: {0} und {1}. Beide funktionieren, besiegte zählen zusammen.",
         "Deux ennemis ont le même ID : {0} et {1}. Les deux fonctionnent, mais leurs défaites sont comptées ensemble.",
         "Dos enemigos tienen el mismo ID: {0} y {1}. Ambos funcionan, pero los derrotados se cuentan juntos.",
         "Due nemici hanno lo stesso ID: {0} e {1}. Funzionano entrambi, ma i nemici sconfitti si contano insieme.")
HOD_TEXT(kMoreConflicts, kNotice, "More mods with the same ID: {0}. The log lists them.", "同じIDのMODがほかにもあります：{0}。ログに一覧があります。",
         "Weitere Mods mit gleicher ID: {0}. Sie stehen im Log.", "Autres mods avec le même ID : {0}. Le journal en donne la liste.",
         "Más mods con el mismo ID: {0}. Están en el registro.", "Altre mod con lo stesso ID: {0}. L'elenco è nel log.")
HOD_TEXT(kCharacterGone, kNotice, "This character isn't installed any more", "このキャラクターはインストールされていません",
         "Dieser Charakter ist nicht mehr installiert", "Ce personnage n'est plus installé", "Este personaje ya no está instalado",
         "Questo personaggio non è più installato")
HOD_TEXT(kThisCharacter, kNotice, "this character", "このキャラクター", "diesen Charakter", "ce personnage", "este personaje",
         "questo personaggio")
HOD_TEXT(kHostLacksPick, kNotice, "The host hasn't got {0}. Pick another one, or ask them to install it.",
         "ホストに{0}がありません。別のキャラクターを選ぶか、ホストにインストールしてもらってください。",
         "Der Host hat {0} nicht. Wähle einen anderen oder bitte den Host, ihn zu installieren.",
         "L'hôte n'a pas {0}. Choisissez-en un autre, ou demandez-lui de l'installer.",
         "El servidor no tiene {0}. Elige otro o pídele que lo instale.",
         "L'ospite non ha {0}. Scegline un altro o chiedigli di installarlo.")
HOD_TEXT(kHostLacksYours, kNotice,
         "The host hasn't got the character you play, so you can't join. Press A to go back, pick another character and join again, "
         "or ask them to install it.",
         "ホストに使用キャラクターがないため、参加できません。Aボタンで戻り、別のキャラクターを選んで参加し直すか、ホストにインストールしてもらってください。",
         "Der Host hat deinen Charakter nicht, daher kannst du nicht beitreten. Gehe mit A zurück, wähle einen anderen Charakter und "
         "tritt erneut bei, oder bitte den Host, ihn zu installieren.",
         "L'hôte n'a pas votre personnage, vous ne pouvez donc pas rejoindre la partie. Appuyez sur A pour revenir, choisissez un "
         "autre personnage et réessayez, ou demandez-lui de l'installer.",
         "El servidor no tiene tu personaje y no puedes unirte. Pulsa A para volver, elige otro personaje y únete de nuevo, o pídele "
         "que lo instale.",
         "L'ospite non ha il tuo personaggio, quindi non puoi partecipare. Premi A per tornare indietro, scegli un altro personaggio "
         "e riprova, o chiedigli di installarlo.")
HOD_TEXT(kStartOnline, kNotice, "Online play is started from HoD Tools", "オンラインプレイはHoD Toolsから始めます",
         "Online-Spiele startest du in HoD Tools", "Le jeu en ligne se lance depuis HoD Tools",
         "El juego online se inicia desde HoD Tools", "Il gioco online si avvia da HoD Tools")

// ---- started without HoD Tools: the mods of the last start (laststart_game.cpp)
HOD_TEXT(kLastMods, kNotice, "Playing with the mods of your last start from HoD Tools",
         "前回HoD Toolsから起動したときのMODでプレイします", "Du spielst mit den Mods deines letzten Starts aus HoD Tools",
         "Vous jouez avec les mods de votre dernier lancement depuis HoD Tools",
         "Juegas con los mods de tu último inicio desde HoD Tools", "Giochi con le mod dell'ultimo avvio da HoD Tools")
HOD_TEXT(kLastModsOff, kNotice, "Started without mods this time", "今回はMODなしで起動しました", "Diesmal ohne Mods gestartet",
         "Lancé sans mods cette fois", "Esta vez has empezado sin mods", "Questa volta avviato senza mod")
HOD_TEXT(kLastModsNone, kNotice,
         "Something has changed since your last start from HoD Tools. Start from there once: until then some chapters may lack their extras.",
         "前回HoD Toolsから起動した後に変更がありました。一度HoD Toolsから起動してください。それまで、一部のチャプターで追加要素が働かないことがあります。",
         "Seit deinem letzten Start aus HoD Tools hat sich etwas geändert. Starte einmal von dort: Bis dahin können manchen Kapiteln Extras fehlen.",
         "Quelque chose a changé depuis votre dernier lancement depuis HoD Tools. Lancez le jeu une fois de là : d'ici là, il peut manquer "
         "des extras à certains chapitres.",
         "Algo ha cambiado desde tu último inicio desde HoD Tools. Inicia una vez desde allí: hasta entonces a algunos capítulos les pueden "
         "faltar extras.",
         "Qualcosa è cambiato dall'ultimo avvio da HoD Tools. Avvia una volta da lì: fino ad allora ad alcuni capitoli possono mancare gli "
         "extra.")
HOD_TEXT(kLastModsTitle, kNotice, "Start with your mods?", "MODありで起動しますか？", "Mit deinen Mods starten?",
         "Démarrer avec vos mods ?", "¿Empezar con tus mods?", "Avviare con le tue mod?")
HOD_TEXT(kLastModsChanged, kNotice,
         "Something has changed since your last start from HoD Tools: game mods, chapters or the game itself. So the game can't "
         "take the same mods. Start it from HoD Tools, or go on without them: what the mods change stays off, installed "
         "chapters and characters stay.",
         "前回HoD Toolsから起動した後に、MOD、チャプター、またはゲーム本体が変わったため、同じMODを使えません。HoD Toolsから起動するか、MODなしで続けてください。"
         "MODによる変更は無効になり、インストール済みのチャプターとキャラクターは残ります。",
         "Seit deinem letzten Start aus HoD Tools hat sich etwas geändert: Mods, Kapitel oder das Spiel selbst. Deshalb kann das "
         "Spiel nicht dieselben Mods nehmen. Starte es aus HoD Tools oder mach ohne sie weiter: Was die Mods ändern, bleibt aus, "
         "installierte Kapitel und Charaktere bleiben.",
         "Quelque chose a changé depuis votre dernier lancement depuis HoD Tools : des mods, des chapitres ou le jeu lui-même. Le "
         "jeu ne peut donc pas prendre les mêmes mods. Lancez-le depuis HoD Tools ou continuez sans eux : leurs changements "
         "restent désactivés, les chapitres et personnages installés restent.",
         "Algo ha cambiado desde tu último inicio desde HoD Tools: mods, capítulos o el propio juego. Por eso el juego no puede "
         "usar los mismos mods. Inícialo desde HoD Tools o sigue sin ellos: lo que cambian queda desactivado y los capítulos y "
         "personajes instalados se quedan.",
         "Qualcosa è cambiato dall'ultimo avvio da HoD Tools: mod, capitoli o il gioco stesso. Perciò il gioco non può usare le "
         "stesse mod. Avvialo da HoD Tools o continua senza: ciò che cambiano resta disattivato, i capitoli e i personaggi "
         "installati restano.")
HOD_TEXT(kLastModsSave, kNotice,
         "There is an older save with items or characters of mods. HoD Tools has to convert it once: start the game from HoD "
         "Tools, or go on without your mods.",
         "MODのアイテムやキャラクターを含む古いセーブデータがあります。HoD Toolsで一度変換する必要があります。HoD Toolsから起動するか、MODなしで続けてください。",
         "Es gibt einen älteren Spielstand mit Gegenständen oder Charakteren aus Mods. HoD Tools muss ihn einmal umwandeln: "
         "Starte das Spiel aus HoD Tools oder mach ohne deine Mods weiter.",
         "Il y a une ancienne sauvegarde avec des objets ou personnages de mods. HoD Tools doit la convertir une fois : lancez le "
         "jeu depuis HoD Tools ou continuez sans vos mods.",
         "Hay una partida guardada antigua con objetos o personajes de mods. HoD Tools debe convertirla una vez: inicia el juego "
         "desde HoD Tools o sigue sin tus mods.",
         "C'è un vecchio salvataggio con oggetti o personaggi di mod. HoD Tools deve convertirlo una volta: avvia il gioco da HoD "
         "Tools o continua senza le tue mod.")
HOD_TEXT(kOpenTools, kNotice, "Open HoD Tools", "HoD Toolsを開く", "HoD Tools öffnen", "Ouvrir HoD Tools", "Abrir HoD Tools",
         "Apri HoD Tools")
HOD_TEXT(kStartWithout, kNotice, "Start without mods", "MODなしで起動", "Ohne Mods starten", "Démarrer sans mods",
         "Empezar sin mods", "Avvia senza mod")
HOD_TEXT(kCloseGame, kNotice, "Close", "閉じる", "Schließen", "Fermer", "Cerrar", "Chiudi")

// ---- replays (play/replay_ids_game.cpp). {0}: a list of the kReplay... below
HOD_TEXT(kReplayGone, kNotice, "This replay needs content that is no longer loaded: {0}.", "このリプレイに必要なコンテンツが読み込まれていません：{0}。",
         "Dieser Film braucht Inhalte, die nicht mehr geladen sind: {0}.",
         "Ce replay a besoin de contenu qui n'est plus chargé : {0}.",
         "Esta secuencia necesita contenido que ya no está cargado: {0}.",
         "Questo filmato richiede contenuti non più caricati: {0}.")
HOD_TEXT(kReplayMissing, kNotice, "This replay needs content that is not installed or is turned off: {0}.",
         "このリプレイに必要なコンテンツがないか、OFFになっています：{0}。",
         "Dieser Film braucht Inhalte, die fehlen oder ausgeschaltet sind: {0}.",
         "Ce replay a besoin de contenu absent ou désactivé : {0}.",
         "Esta secuencia necesita contenido que falta o está desactivado: {0}.",
         "Questo filmato richiede contenuti mancanti o disattivati: {0}.")
HOD_TEXT(kReplayDamaged, kNotice, "This replay's mod content table is damaged.", "このリプレイのMOD情報が破損しています。",
         "Die Mod-Daten dieses Films sind beschädigt.", "Les données de mods de ce replay sont corrompues.",
         "Los datos de mods de esta secuencia están dañados.", "I dati delle mod di questo filmato sono rovinati.")
HOD_TEXT(kReplayCharacters, kNotice, "characters ({0})", "キャラクター（{0}）", "Charaktere ({0})", "personnages ({0})", "personajes ({0})",
         "personaggi ({0})")
HOD_TEXT(kReplayChapters, kNotice, "chapters ({0})", "章（{0}）", "Kapitel ({0})", "chapitres ({0})", "capítulos ({0})", "capitoli ({0})")
HOD_TEXT(kReplayItems, kNotice, "items ({0})", "アイテム（{0}）", "Gegenstände ({0})", "items ({0})", "objetos ({0})", "oggetti ({0})")
HOD_TEXT(kReplayEnemies, kNotice, "enemies ({0})", "敵（{0}）", "Gegner ({0})", "ennemis ({0})", "enemigos ({0})", "nemici ({0})")

// ---- Discord and Steam (online/game/discord_game.cpp, steam_session.cpp)
HOD_TEXT(kDiscordFailed, kNotice, "Discord Join: the game could not restart into that room (error {0}).",
         "Discordからの参加：ゲームを再起動できませんでした（エラー{0}）。",
         "Discord-Beitritt: Das Spiel konnte nicht in diesen Raum neu starten (Fehler {0}).",
         "Rejoindre par Discord : le jeu n'a pas pu redémarrer dans ce salon (erreur {0}).",
         "Unirse por Discord: el juego no ha podido reiniciarse en esa sala (error {0}).",
         "Partecipa da Discord: impossibile riavviare il gioco in quella stanza (errore {0}).")
HOD_TEXT(kDiscordJoining, kNotice, "Joining through Discord: OpenHoD restarts into the room.",
         "Discordから参加します：OpenHoDを再起動してルームに入ります。", "Beitritt über Discord: OpenHoD startet neu in den Raum.",
         "Vous rejoignez la partie par Discord : OpenHoD redémarre dans le salon.",
         "Uniéndose por Discord: OpenHoD se reinicia en la sala.",
         "Partecipazione da Discord: OpenHoD si riavvia nella stanza.")
HOD_TEXT(kDiscordQuitFirst, kNotice, "To join that game from Discord, quit this online game first, then use Join again.",
         "Discordから参加するには、今のオンラインゲームを終了してから、もう一度参加してください。",
         "Um von Discord aus beizutreten, verlasse zuerst dieses Online-Spiel und tritt dann erneut bei.",
         "Pour rejoindre cette partie depuis Discord, quittez d'abord cette partie en ligne, puis réessayez.",
         "Para unirte a esa partida desde Discord, sal antes de esta partida online y vuelve a intentarlo.",
         "Per partecipare a quella partita da Discord, esci prima da questa partita online, poi riprova.")
HOD_TEXT(kDiscordMenusFirst, kNotice, "To join that game from Discord, go back to the menus, then use Join again.",
         "Discordから参加するには、メニューに戻ってから、もう一度参加してください。",
         "Um von Discord aus beizutreten, gehe zurück ins Menü und tritt dann erneut bei.",
         "Pour rejoindre cette partie depuis Discord, revenez aux menus, puis réessayez.",
         "Para unirte a esa partida desde Discord, vuelve a los menús e inténtalo de nuevo.",
         "Per partecipare a quella partita da Discord, torna ai menu, poi riprova.")
HOD_TEXT(kSteamJoin, kNotice, "To join {0}, leave this game and join from the Mod Loader (Steam join).",
         "{0}さんのゲームに参加するには、このゲームを終了し、Mod LoaderのSteam参加を使ってください。",
         "Um {0} beizutreten, verlasse dieses Spiel und tritt im Mod Loader über Steam bei.",
         "Pour rejoindre {0}, quittez ce jeu et passez par le Mod Loader (Steam).",
         "Para unirte a {0}, sal de este juego y únete desde el Mod Loader (Steam).",
         "Per unirti a {0}, esci da questo gioco e partecipa dal Mod Loader (Steam).")

// ---- online play (online/game). {0} is mostly the other player's name
HOD_TEXT(kMember, kNotice, "player {0}", "プレイヤー{0}", "Spieler {0}", "joueur {0}", "jugador {0}", "giocatore {0}")
HOD_TEXT(kYouLeft, kNotice, "You left the online game.", "オンラインゲームから離脱しました。", "Du hast das Online-Spiel verlassen.",
         "Vous avez quitté la partie en ligne.", "Has salido de la partida online.", "Hai lasciato la partita online.")
HOD_TEXT(kYouLeftRoom, kNotice, "You left the room.", "ルームから離脱しました。", "Du hast den Raum verlassen.",
         "Vous avez quitté la salle.", "Has salido de la sala.", "Hai lasciato la stanza.")
HOD_TEXT(kNotStarted, kNotice, "Online did not start: {0}. Playing offline.", "オンラインを開始できませんでした：{0}。オフラインで遊びます。",
         "Online wurde nicht gestartet: {0}. Du spielst offline.", "Le jeu en ligne n'a pas démarré : {0}. Vous jouez hors ligne.",
         "El modo online no se ha iniciado: {0}. Juegas sin conexión.", "L'online non è partito: {0}. Giochi offline.")
// ... why, inside that sentence: a guest's host that is not there or says nothing
HOD_TEXT(kHostNoAnswer, kNotice, "the host did not answer", "ホストから応答がありません", "Der Host hat nicht geantwortet", "l'hôte n'a pas répondu",
         "el anfitrión no ha respondido", "l'host non ha risposto")
// a room with a room code gets no more time from the room server (online/room/player_text.h EndingText): when it ends, and why
HOD_TEXT(kCodeEndsDown, kNotice, "This room ends at {0}: room codes don't work right now.", "このルームは{0}に終わります。ルームコードは今使えません。",
         "Dieser Raum endet um {0}: Raumcodes gehen gerade nicht.", "Ce salon se termine à {0} : les codes ne marchent pas en ce moment.",
         "Esta sala termina a las {0}: los códigos no funcionan ahora.", "Questa stanza finisce alle {0}: i codici ora non funzionano.")
HOD_TEXT(kCodeEndsLimit, kNotice, "This room ends at {0}: the free amount for room codes is used up.",
         "このルームは{0}に終わります。ルームコードの無料分を使い切りました。", "Dieser Raum endet um {0}: Die Freimenge für Raumcodes ist verbraucht.",
         "Ce salon se termine à {0} : le quota gratuit des codes est épuisé.", "Esta sala termina a las {0}: se agotó la cuota gratuita de los códigos.",
         "Questa stanza finisce alle {0}: la quota gratuita dei codici è finita.")
HOD_TEXT(kCodeEndsAway, kNotice, "This room ends at {0}: the room server can't be reached.", "このルームは{0}に終わります。ルームサーバーに接続できません。",
         "Dieser Raum endet um {0}: Der Raumserver ist nicht erreichbar.", "Ce salon se termine à {0} : le serveur des salons est injoignable.",
         "Esta sala termina a las {0}: no se llega al servidor de salas.", "Questa stanza finisce alle {0}: il server delle stanze non risponde.")
HOD_TEXT(kForwardPort, kNotice, "Players outside your network need UDP port {0} forwarded to this PC.",
         "ほかのネットワークのプレイヤーが参加するには、UDPポート{0}をこのPCに転送する必要があります。",
         "Für Spieler außerhalb deines Netzwerks muss UDP-Port {0} an diesen PC weitergeleitet werden.",
         "Pour les joueurs hors de votre réseau, le port UDP {0} doit être redirigé vers ce PC.",
         "Para los jugadores de fuera de tu red, el puerto UDP {0} debe redirigirse a este PC.",
         "Per i giocatori fuori dalla tua rete, la porta UDP {0} deve essere inoltrata a questo PC.")
// the router's own outside address is no public one; one of the four after it says what helps
HOD_TEXT(kPortBehind, kNotice, "Your router can't let players from the internet in: it is behind a second router or your provider's network.",
         "ルーターがインターネットからの参加者を通せません。別のルーターか、プロバイダーのネットワークの内側にあります。",
         "Dein Router kann keine Spieler aus dem Internet einlassen: Er hängt hinter einem zweiten Router oder dem Netz deines Anbieters.",
         "Votre routeur ne peut pas laisser entrer les joueurs d'Internet : il est derrière un second routeur ou le réseau de votre opérateur.",
         "Tu router no puede dejar entrar a jugadores de Internet: está detrás de otro router o de la red de tu proveedor.",
         "Il tuo router non può far entrare giocatori da Internet: è dietro un secondo router o la rete del tuo operatore.")
HOD_TEXT(kPortUseCodesSteam, kNotice, "Use a room code or Steam for players outside your network.",
         "ほかのネットワークの人とは、ルームコードかSteamを使ってください。",
         "Nimm für Spieler außerhalb deines Netzwerks einen Raumcode oder Steam.",
         "Pour les joueurs hors de votre réseau, utilisez un code de salon ou Steam.",
         "Para los jugadores de fuera de tu red, usa un código de sala o Steam.",
         "Per i giocatori fuori dalla tua rete, usa il codice della stanza o Steam.")
HOD_TEXT(kPortUseSteam, kNotice, "Use Steam for players outside your network.", "ほかのネットワークの人とは、Steamを使ってください。",
         "Nimm für Spieler außerhalb deines Netzwerks Steam.", "Pour les joueurs hors de votre réseau, utilisez Steam.",
         "Para los jugadores de fuera de tu red, usa Steam.", "Per i giocatori fuori dalla tua rete, usa Steam.")
HOD_TEXT(kPortUseCodes, kNotice, "Use a room code for players outside your network.", "ほかのネットワークの人とは、ルームコードを使ってください。",
         "Nimm für Spieler außerhalb deines Netzwerks einen Raumcode.", "Pour les joueurs hors de votre réseau, utilisez un code de salon.",
         "Para los jugadores de fuera de tu red, usa un código de sala.", "Per i giocatori fuori dalla tua rete, usa il codice della stanza.")
HOD_TEXT(kPortOtherHost, kNotice, "For players outside your network, let somebody else open the room.",
         "ほかのネットワークの人と遊ぶときは、別の人にルームを開いてもらってください。",
         "Lass für Spieler außerhalb deines Netzwerks jemand anderen den Raum öffnen.",
         "Pour les joueurs hors de votre réseau, laissez quelqu'un d'autre ouvrir le salon.",
         "Para los jugadores de fuera de tu red, deja que otra persona abra la sala.",
         "Per i giocatori fuori dalla tua rete, lascia che un altro apra la stanza.")
HOD_TEXT(kPortMoved, kNotice, "Your direct code has changed: the router has a new address or port. Send new players the new code.",
         "直通コードが変わりました。ルーターのアドレスかポートが新しくなったためです。これから参加する人には新しいコードを送ってください。",
         "Dein Code hat sich geändert: Der Router hat eine neue Adresse oder einen neuen Port. Schick neuen Spielern den neuen Code.",
         "Votre code direct a changé : le routeur a une nouvelle adresse ou un nouveau port. Envoyez le nouveau code aux prochains joueurs.",
         "Tu código directo ha cambiado: el router tiene otra dirección u otro puerto. Envía el código nuevo a quien quiera unirse.",
         "Il tuo codice diretto è cambiato: il router ha un nuovo indirizzo o una nuova porta. Manda il nuovo codice a chi vuole unirsi.")
HOD_TEXT(kPortLost, kNotice, "The router no longer keeps your port open. For now nobody new from outside your network can join.",
         "ルーターがポートを閉じました。今はほかのネットワークから新しい人が参加できません。",
         "Der Router hält deinen Port nicht mehr offen. Von außerhalb deines Netzwerks kann gerade niemand Neues beitreten.",
         "Le routeur ne garde plus votre port ouvert. Pour l'instant, personne d'autre hors de votre réseau ne peut venir.",
         "El router ya no mantiene abierto tu puerto. Por ahora no puede entrar nadie más de fuera de tu red.",
         "Il router non tiene più aperta la tua porta. Per ora non può entrare nessun altro da fuori della tua rete.")
HOD_TEXT(kPortBack, kNotice, "The router has opened your port again. New players can join with the same code.",
         "ルーターがポートをまた開きました。同じコードで新しい人が参加できます。",
         "Der Router hat deinen Port wieder geöffnet. Neue Spieler können mit demselben Code beitreten.",
         "Le routeur a rouvert votre port. D'autres joueurs peuvent venir avec le même code.",
         "El router ha vuelto a abrir tu puerto. Pueden entrar más jugadores con el mismo código.",
         "Il router ha riaperto la tua porta. Possono entrare altri giocatori con lo stesso codice.")
// (a player whose name the game's fonts can't draw, by the place in the room: drawnname.h; at most 15 bytes with two digits)
HOD_TEXT(kPlayerPlace, kPageLine, "Player {0}", "Player {0}", "Spieler {0}", "Joueur {0}", "Jugador {0}", "Giocatore {0}")
// (what a level, a character or an item is called: chsync_game.cpp, idsync_game.cpp)
HOD_TEXT(kNamed, kNotice, "\"{0}\"", "「{0}」", "\"{0}\"", "\"{0}\"", "\"{0}\"", "\"{0}\"")
HOD_TEXT(kLevelId, kNotice, "level {0}", "レベル{0}", "Level {0}", "niveau {0}", "nivel {0}", "livello {0}")
HOD_TEXT(kLevelNoId, kNotice, "no level UUID on their PC, and this PC has no such level under that number",
         "相手のPCにレベルのUUIDがなく、このPCにその番号のレベルもありません",
         "ohne Level-UUID auf dem anderen PC, und dieser PC hat kein Level mit dieser Nummer",
         "pas d'UUID de niveau sur l'autre PC, et aucun niveau de ce numéro sur ce PC",
         "sin UUID de nivel en el otro PC, y este PC no tiene un nivel con ese número",
         "nessun UUID di livello sull'altro PC, e nessun livello con quel numero su questo PC")
HOD_TEXT(kStageDiffersStarted, kNotice,
         "You have a different version of this stage than the host (its chapter {0}, your chapter {1}, {2}). You left the room.",
         "このステージのバージョンがホストと違います（ホストの章{0}、自分の章{1}、{2}）。ルームから離脱しました。",
         "Deine Version dieser Stage ist anders als die des Hosts (Kapitel {0} beim Host, Kapitel {1} bei dir, {2}). Du hast "
         "den Raum verlassen.",
         "Votre version de ce niveau n'est pas celle de l'hôte (son chapitre {0}, votre chapitre {1}, {2}). Vous avez quitté la "
         "salle.",
         "Tu versión de esta fase no es la del servidor (su capítulo {0}, tu capítulo {1}, {2}). Has salido de la sala.",
         "La tua versione di questo livello non è quella dell'ospite (suo capitolo {0}, tuo capitolo {1}, {2}). Hai lasciato la "
         "stanza.")
HOD_TEXT(kStageDiffers, kNotice,
         "You have a different version of this stage than the host (its chapter {0}, your chapter {1}, {2}). If the host starts "
         "it, you'll leave the game.",
         "このステージのバージョンがホストと違います（ホストの章{0}、自分の章{1}、{2}）。ホストが始めると、ゲームから離脱します。",
         "Deine Version dieser Stage ist anders als die des Hosts (Kapitel {0} beim Host, Kapitel {1} bei dir, {2}). Startet "
         "der Host sie, verlässt du das Spiel.",
         "Votre version de ce niveau n'est pas celle de l'hôte (son chapitre {0}, votre chapitre {1}, {2}). Si l'hôte le lance, "
         "vous quitterez la partie.",
         "Tu versión de esta fase no es la del servidor (su capítulo {0}, tu capítulo {1}, {2}). Si el servidor la inicia, "
         "saldrás de la partida.",
         "La tua versione di questo livello non è quella dell'ospite (suo capitolo {0}, tuo capitolo {1}, {2}). Se l'ospite lo "
         "avvia, lascerai la partita.")
HOD_TEXT(kChapterMissingStarted, kNotice,
         "The host started its chapter {0}, which isn't installed on this PC ({1}). You left the room. To play it, ask the host "
         "for the level, add it in HoD Tools (Mod Loader) and start the game again.",
         "ホストが始めた章{0}は、このPCにインストールされていません（{1}）。ルームから離脱しました。遊ぶには、ホストからレベルをもらい、HoD Tools（Mod Loader）で追加して、ゲームを始め直してください。",
         "Der Host hat sein Kapitel {0} gestartet, das auf diesem PC nicht installiert ist ({1}). Du hast den Raum verlassen. "
         "Um es zu spielen, bitte den Host um das Level, füge es in HoD Tools (Mod Loader) hinzu und starte das Spiel neu.",
         "L'hôte a lancé son chapitre {0}, qui n'est pas installé sur ce PC ({1}). Vous avez quitté la salle. Pour y jouer, "
         "demandez le niveau à l'hôte, ajoutez-le dans HoD Tools (Mod Loader) et relancez le jeu.",
         "El servidor ha iniciado su capítulo {0}, que no está instalado en este PC ({1}). Has salido de la sala. Para jugarlo, "
         "pide el nivel al servidor, añádelo en HoD Tools (Mod Loader) y vuelve a iniciar el juego.",
         "L'ospite ha avviato il suo capitolo {0}, che non è installato su questo PC ({1}). Hai lasciato la stanza. Per "
         "giocarlo, chiedi il livello all'ospite, aggiungilo in HoD Tools (Mod Loader) e riavvia il gioco.")
HOD_TEXT(kChapterMissing, kNotice,
         "The host picked its chapter {0}, which isn't installed on this PC ({1}). If the host starts it, you'll leave the "
         "game. To play it, ask the host for the level, add it in HoD Tools (Mod Loader) and start the game again.",
         "ホストが選んだ章{0}は、このPCにインストールされていません（{1}）。ホストが始めると、ゲームから離脱します。遊ぶには、ホストからレベルをもらい、HoD Tools（Mod Loader）で追加して、ゲームを始め直してください。",
         "Der Host hat sein Kapitel {0} gewählt, das auf diesem PC nicht installiert ist ({1}). Startet er es, verlässt du das "
         "Spiel. Um es zu spielen, bitte den Host um das Level, füge es in HoD Tools (Mod Loader) hinzu und starte das Spiel "
         "neu.",
         "L'hôte a choisi son chapitre {0}, qui n'est pas installé sur ce PC ({1}). S'il le lance, vous quitterez la partie. "
         "Pour y jouer, demandez le niveau à l'hôte, ajoutez-le dans HoD Tools (Mod Loader) et relancez le jeu.",
         "El servidor ha elegido su capítulo {0}, que no está instalado en este PC ({1}). Si lo inicia, saldrás de la partida. "
         "Para jugarlo, pide el nivel al servidor, añádelo en HoD Tools (Mod Loader) y vuelve a iniciar el juego.",
         "L'ospite ha scelto il suo capitolo {0}, che non è installato su questo PC ({1}). Se lo avvia, lascerai la partita. "
         "Per giocarlo, chiedi il livello all'ospite, aggiungilo in HoD Tools (Mod Loader) e riavvia il gioco.")
HOD_TEXT(kRoomChapterMissing, kNotice,
         "You can't join {0}'s room now: it plays a level that is missing on this PC or isn't installed yet ({1}). HoD Tools' "
         "Online window shows what you're missing. Install the level there and start the game again.",
         "今は{0}さんのルームに参加できません。このPCにない、またはまだインストールされていないレベルで遊んでいるためです（{1}）。足りないものはHoD ToolsのOnlineウィンドウで確認できます。レベルをインストールして、ゲームを始め直してください。",
         "Du kannst dem Raum von {0} gerade nicht beitreten: Dort wird ein Level gespielt, das auf diesem PC fehlt oder noch nicht "
         "installiert ist ({1}). Was dir fehlt, zeigt das Fenster Online in HoD Tools. Installiere das Level dort und starte das "
         "Spiel neu.",
         "Vous ne pouvez pas rejoindre la salle de {0} pour l'instant : on y joue un niveau qui manque sur ce PC ou n'y est pas encore installé "
         "({1}). La fenêtre Online de HoD Tools montre ce qu'il vous manque. Installez-y le niveau et relancez le jeu.",
         "Ahora no puedes entrar en la sala de {0}: en ella se juega un nivel que falta en este PC o que aún no está instalado ({1}). "
         "La ventana Online de HoD Tools muestra lo que te falta. Instala allí el nivel y vuelve a iniciar el juego.",
         "Ora non puoi entrare nella stanza di {0}: vi si gioca un livello che manca su questo PC o non è ancora installato ({1}). "
         "La finestra Online di HoD Tools mostra che cosa ti manca. Installa lì il livello e riavvia il gioco.")
HOD_TEXT(kTheirStageDiffers, kNotice,
         "{0} has a different version of your chapter {1} ({2}): if you start it, they'll leave the game.",
         "{0}さんの章{1}は、自分のものとバージョンが違います（{2}）。始めると、{0}さんはゲームから離脱します。",
         "{0} hat eine andere Version deines Kapitels {1} ({2}): Startest du es, verlässt {0} das Spiel.",
         "{0} a une autre version de votre chapitre {1} ({2}) : si vous le lancez, {0} quittera la partie.",
         "{0} tiene otra versión de tu capítulo {1} ({2}): si lo inicias, {0} saldrá de la partida.",
         "{0} ha un'altra versione del tuo capitolo {1} ({2}): se lo avvii, {0} lascerà la partita.")
HOD_TEXT(kTheyLackChapter, kNotice,
         "{0} hasn't got your chapter {1} ({2}): if you start it, they'll leave the game. Send them the level to add in HoD "
         "Tools (Mod Loader), or pick another chapter.",
         "{0}さんは章{1}を持っていません（{2}）。始めると、{0}さんはゲームから離脱します。レベルを渡してHoD Tools（Mod Loader）で追加してもらうか、別の章を選んでください。",
         "{0} hat dein Kapitel {1} nicht ({2}): Startest du es, verlässt {0} das Spiel. Schicke {0} das Level für HoD Tools "
         "(Mod Loader) oder wähle ein anderes Kapitel.",
         "{0} n'a pas votre chapitre {1} ({2}) : si vous le lancez, {0} quittera la partie. Envoyez-lui le niveau, à ajouter "
         "dans HoD Tools (Mod Loader), ou choisissez un autre chapitre.",
         "{0} no tiene tu capítulo {1} ({2}): si lo inicias, {0} saldrá de la partida. Envíale el nivel para que lo añada en "
         "HoD Tools (Mod Loader) o elige otro capítulo.",
         "{0} non ha il tuo capitolo {1} ({2}): se lo avvii, {0} lascerà la partita. Mandagli il livello da aggiungere in HoD "
         "Tools (Mod Loader) o scegli un altro capitolo.")
HOD_TEXT(kNoChapterList, kNotice,
         "The host started a stage, but its chapter list never reached this PC, so the stage can't be matched here. You "
         "left the room.",
         "ホストがステージを始めましたが、章の一覧がこのPCに届いていないため、ステージを確認できません。ルームから離脱しました。",
         "Der Host hat eine Stage gestartet, aber seine Kapitelliste ist nie auf diesem PC angekommen. Du hast den Raum "
         "verlassen.",
         "L'hôte a lancé un niveau, mais sa liste de chapitres n'est jamais arrivée sur ce PC. Vous avez quitté la salle.",
         "El servidor ha iniciado una fase, pero su lista de capítulos no ha llegado a este PC. Has salido de la sala.",
         "L'ospite ha avviato un livello, ma il suo elenco di capitoli non è arrivato a questo PC. Hai lasciato la stanza.")
HOD_TEXT(kStageWithMissing, kNotice,
         "The host started a stage with {0}, whose character isn't installed on this PC. You left the room.",
         "ホストがステージを始めましたが、{0}さんのキャラクターがこのPCにインストールされていません。ルームから離脱しました。",
         "Der Host hat eine Stage mit {0} gestartet, dessen Charakter auf diesem PC nicht installiert ist. Du hast den Raum verlassen.",
         "L'hôte a lancé un niveau avec {0}, dont le personnage n'est pas installé sur ce PC. Vous avez quitté la salle.",
         "El servidor ha iniciado una fase con {0}, cuyo personaje no está instalado en este PC. Has salido de la sala.",
         "L'ospite ha avviato un livello con {0}, il cui personaggio non è installato su questo PC. Hai lasciato la stanza.")

// (enemies' number at a stage's start: countsync_game.cpp; each is followed by kYouLeftRoom)
HOD_TEXT(kNoMemory, kNotice, "This PC doesn't have enough free memory for this chapter's enemies.",
         "この章の敵を出すためのメモリがこのPCに足りません。", "Dieser PC hat nicht genug freien Speicher für die Gegner dieses Kapitels.",
         "Ce PC n'a pas assez de mémoire libre pour les ennemis de ce chapitre.",
         "Este PC no tiene suficiente memoria libre para los enemigos de este capítulo.",
         "Questo PC non ha abbastanza memoria libera per i nemici di questo capitolo.")
HOD_TEXT(kOutOfMemory, kNotice, "This PC ran out of memory for this chapter's enemies.", "この章の敵を出している間に、このPCのメモリが足りなくなりました。",
         "Diesem PC ist der Speicher für die Gegner dieses Kapitels ausgegangen.",
         "Ce PC n'a plus assez de mémoire pour les ennemis de ce chapitre.",
         "Este PC se ha quedado sin memoria para los enemigos de este capítulo.",
         "Questo PC ha esaurito la memoria per i nemici di questo capitolo.")
HOD_TEXT(kChapterNotSame, kNotice, "Your copy of this chapter isn't the same as the host's.", "この章のデータがホストと違います。",
         "Deine Kopie dieses Kapitels ist nicht dieselbe wie die des Hosts.",
         "Votre copie de ce chapitre n'est pas la même que celle de l'hôte.",
         "Tu copia de este capítulo no es igual que la del servidor.",
         "La tua copia di questo capitolo non è uguale a quella dell'ospite.")
HOD_TEXT(kHostLeftLoading, kNotice, "The host left while the stage was loading.", "ステージの読み込み中にホストが離脱しました。",
         "Der Host hat das Spiel verlassen, während die Stage geladen wurde.",
         "L'hôte est parti pendant le chargement du niveau.", "El servidor se ha ido mientras se cargaba la fase.",
         "L'ospite è uscito durante il caricamento del livello.")
HOD_TEXT(kTooSlow, kNotice, "The stage took too long to load on this PC, so the others started without you.",
         "ステージの読み込みに時間がかかりすぎたため、ほかのプレイヤーが先に始めました。",
         "Die Stage hat auf diesem PC zu lange geladen, daher haben die anderen ohne dich angefangen.",
         "Le niveau a mis trop de temps à charger sur ce PC : les autres ont commencé sans vous.",
         "La fase ha tardado demasiado en cargarse en este PC y los demás han empezado sin ti.",
         "Il livello ha impiegato troppo tempo a caricarsi su questo PC: gli altri hanno iniziato senza di te.")
HOD_TEXT(kLoadStopped, kNotice, "The stage's files stopped loading on this PC.", "ステージの読み込みがこのPCで止まりました。",
         "Die Dateien der Stage wurden auf diesem PC nicht weiter geladen.",
         "Le chargement du niveau s'est arrêté sur ce PC.", "La carga de la fase se ha detenido en este PC.",
         "Il caricamento del livello si è fermato su questo PC.")
HOD_TEXT(kStartAgain, kNotice, "If the stage doesn't start, close the game and start it again.",
         "ステージが始まらないときは、ゲームを終了してもう一度始めてください。",
         "Wenn die Stage nicht startet, schließe das Spiel und starte es neu.",
         "Si le niveau ne démarre pas, fermez le jeu et relancez-le.", "Si la fase no empieza, cierra el juego y vuelve a iniciarlo.",
         "Se il livello non parte, chiudi il gioco e riavvialo.")
HOD_TEXT(kHostSilent, kNotice, "The host didn't answer while the stage was loading.", "ステージの読み込み中、ホストから応答がありませんでした。",
         "Der Host hat beim Laden der Stage nicht geantwortet.", "L'hôte n'a pas répondu pendant le chargement du niveau.",
         "El servidor no ha respondido mientras se cargaba la fase.", "L'ospite non ha risposto durante il caricamento del livello.")
HOD_TEXT(kStageNotOnline, kNotice, "The stage couldn't be started online.", "オンラインでステージを始められませんでした。",
         "Die Stage konnte nicht online gestartet werden.", "Le niveau n'a pas pu démarrer en ligne.",
         "No se ha podido iniciar la fase online.", "Impossibile avviare il livello online.")
HOD_TEXT(kStartNotHeard, kNotice, "The host's stage start didn't reach this PC. You left the room.",
         "ホストのステージ開始がこのPCに届きませんでした。ルームから離脱しました。",
         "Der Start der Stage ist nicht auf diesem PC angekommen. Du hast den Raum verlassen.",
         "Le départ du niveau n'est pas arrivé sur ce PC. Vous avez quitté la salle.",
         "El inicio de la fase no ha llegado a este PC. Has salido de la sala.",
         "L'avvio del livello non è arrivato a questo PC. Hai lasciato la stanza.")
HOD_TEXT(kLostBeforeStart, kNotice, "The connection was lost before the stage started. You left the room.",
         "ステージが始まる前に接続が切れました。ルームから離脱しました。",
         "Die Verbindung ging vor dem Start der Stage verloren. Du hast den Raum verlassen.",
         "La connexion a été perdue avant le début du niveau. Vous avez quitté la salle.",
         "La conexión se ha perdido antes de empezar la fase. Has salido de la sala.",
         "La connessione è caduta prima dell'inizio del livello. Hai lasciato la stanza.")

// (characters and items the others haven't got: idsync_game.cpp)
HOD_TEXT(kTheyLackCharacter, kNotice,
         "{0} hasn't got your character ({1}) and sees Axe Armor in its place. You can play on together.",
         "{0}さんは自分のキャラクター（{1}）を持っていないため、相手の画面では代わりにアックスアーマーが表示されます。このまま一緒にプレイできます。",
         "{0} hat deinen Charakter nicht ({1}) und sieht an seiner Stelle Axe Armor. Ihr könnt trotzdem zusammen spielen.",
         "{0} n'a pas votre personnage ({1}) et voit Axe Armor à sa place. Vous pouvez quand même jouer ensemble.",
         "{0} no tiene tu personaje ({1}) y ve en su lugar a Axe Armor. Podéis seguir jugando juntos.",
         "{0} non ha il tuo personaggio ({1}) e al suo posto vede Axe Armor. Potete comunque giocare insieme.")
HOD_TEXT(kTheyLackItem, kNotice, "{0} hasn't got your item ({1}): it shows as empty on their screen.",
         "{0}さんは自分のアイテム（{1}）を持っていません。相手の画面では空に見えます。",
         "{0} hat deinen Gegenstand nicht ({1}): Dort wird er als leer angezeigt.",
         "{0} n'a pas votre item ({1}) : il apparaît vide sur son écran.", "{0} no tiene tu objeto ({1}): en su pantalla sale vacío.",
         "{0} non ha il tuo oggetto ({1}): sul suo schermo appare vuoto.")
HOD_TEXT(kItemTooWide, kNotice, "{0}, numbered here past what the record holds", "{0}、このPCでの番号が大きすぎます",
         "{0}, die Nummer auf diesem PC ist zu groß", "{0}, son numéro sur ce PC est trop grand", "{0}, su número en este PC es demasiado alto",
         "{0}, il suo numero su questo PC è troppo alto")
HOD_TEXT(kItemNoId, kNotice, "their item {0}, which has no UUID there", "相手のアイテム{0}、UUIDなし", "Gegenstand {0} dort, ohne UUID",
         "son item {0}, sans UUID", "su objeto {0}, sin UUID", "il suo oggetto {0}, senza UUID")
HOD_TEXT(kNumberNoId, kNotice, "their number {0}, which has no UUID there and is something else or nothing here",
         "相手の番号{0}、UUIDなし、このPCでは別のものか空き", "Nummer {0} dort, ohne UUID, hier etwas anderes oder nichts",
         "son numéro {0}, sans UUID, ici autre chose ou rien", "su número {0}, sin UUID, aquí es otra cosa o nada",
         "il suo numero {0}, senza UUID, qui è altro o niente")
HOD_TEXT(kShotNotShown, kNotice, "{0} uses an item that isn't installed on this PC ({1}): its shots or guardian soul aren't shown here.",
         "{0}さんが使うアイテムは、このPCにインストールされていません（{1}）。攻撃やガーディアンソウルは表示されません。",
         "{0} benutzt einen Gegenstand, der auf diesem PC nicht installiert ist ({1}): Seine Schüsse oder Wächterseele werden hier nicht "
         "gezeigt.",
         "{0} utilise un item qui n'est pas installé sur ce PC ({1}) : ses tirs ou son âme gardienne ne sont pas affichés ici.",
         "{0} usa un objeto que no está instalado en este PC ({1}): sus disparos o su alma guardiana no se ven aquí.",
         "{0} usa un oggetto che non è installato su questo PC ({1}): i suoi colpi o la sua anima guardiana non si vedono qui.")
HOD_TEXT(kItemEmptyHere, kNotice, "{0} uses an item that isn't installed on this PC ({1}): it shows as empty here.",
         "{0}さんが使うアイテムは、このPCにインストールされていません（{1}）。このPCでは空に見えます。",
         "{0} benutzt einen Gegenstand, der auf diesem PC nicht installiert ist ({1}): Hier wird er als leer angezeigt.",
         "{0} utilise un item qui n'est pas installé sur ce PC ({1}) : il apparaît vide ici.",
         "{0} usa un objeto que no está instalado en este PC ({1}): aquí sale vacío.",
         "{0} usa un oggetto che non è installato su questo PC ({1}): qui appare vuoto.")
HOD_TEXT(kPickRefused, kNotice,
         "{0} picked a character that isn't installed on this PC ({1}): they were told to pick another. Install it, or let them pick "
         "another.",
         "{0}さんが選んだキャラクターは、このPCにインストールされていません（{1}）。別のキャラクターを選ぶよう伝えました。インストールするか、選び直してもらってください。",
         "{0} hat einen Charakter gewählt, der auf diesem PC nicht installiert ist ({1}), und soll nun einen anderen wählen. "
         "Installiere ihn oder warte auf eine andere Wahl.",
         "{0} a choisi un personnage qui n'est pas installé sur ce PC ({1}) et doit en choisir un autre. Installez-le, ou attendez un "
         "autre choix.",
         "{0} ha elegido un personaje que no está instalado en este PC ({1}) y debe elegir otro. Instálalo o espera a que elija otro.",
         "{0} ha scelto un personaggio che non è installato su questo PC ({1}) e deve sceglierne un altro. Installalo o attendi un'altra "
         "scelta.")
HOD_TEXT(kJoinRefused, kNotice,
         "{0} wants to join with a character that isn't installed on this PC ({1}): they were not let in. Install it, or let them pick "
         "another.",
         "{0}さんのキャラクターがこのPCにインストールされていないため（{1}）、参加を断りました。インストールするか、別のキャラクターを選んでもらってください。",
         "{0} möchte mit einem Charakter beitreten, der auf diesem PC nicht installiert ist ({1}), und wurde abgelehnt. Installiere ihn "
         "oder bitte um einen anderen.",
         "{0} veut entrer avec un personnage qui n'est pas installé sur ce PC ({1}) : l'entrée a été refusée. Installez-le, ou demandez "
         "d'en choisir un autre.",
         "{0} quiere unirse con un personaje que no está instalado en este PC ({1}) y no ha podido entrar. Instálalo o pide que elija "
         "otro.",
         "{0} vuole partecipare con un personaggio che non è installato su questo PC ({1}): l'ingresso è stato rifiutato. Installalo o "
         "chiedi di sceglierne un altro.")
HOD_TEXT(kPlaysStandIn, kNotice,
         "{0} plays {1}, which isn't installed on this PC. You see Axe Armor in its place.",
         "{0}さんのキャラクター{1}は、このPCにインストールされていません。代わりにアックスアーマーが表示されます。",
         "{0} spielt {1}. Dieser Charakter ist auf diesem PC nicht installiert, du siehst an seiner Stelle Axe Armor.",
         "{0} joue {1}, qui n'est pas installé sur ce PC. Vous voyez Axe Armor à sa place.",
         "{0} juega con {1}, que no está instalado en este PC. En su lugar ves a Axe Armor.",
         "{0} gioca con {1}, che non è installato su questo PC. Al suo posto vedi Axe Armor.")
HOD_TEXT(kPlaysStandInMod, kNotice,
         "{0} plays {1}, which isn't installed on this PC. You see Axe Armor in its place. To see {1}, get the "
         "mod \"{2}\".",
         "{0}さんのキャラクター{1}は、このPCにインストールされていません。代わりにアックスアーマーが表示されます。{1}を表示するには、MOD「{2}」をインストールしてください。",
         "{0} spielt {1}. Dieser Charakter ist auf diesem PC nicht installiert, du siehst an seiner Stelle Axe Armor. "
         "Um {1} zu sehen, brauchst du die Mod \"{2}\".",
         "{0} joue {1}, qui n'est pas installé sur ce PC. Vous voyez Axe Armor à sa place. Pour voir {1}, installez le mod "
         "\"{2}\".",
         "{0} juega con {1}, que no está instalado en este PC. En su lugar ves a Axe Armor. Para ver a {1}, instala el mod "
         "\"{2}\".",
         "{0} gioca con {1}, che non è installato su questo PC. Al suo posto vedi Axe Armor. Per vedere {1}, installa la "
         "mod \"{2}\".")
HOD_TEXT(kPlaysStandInDlc, kNotice,
         "{0} plays {1}. This PC doesn't have that DLC character, so you see Axe Armor in its place.",
         "{0}さんのキャラクターは{1}です。このPCにはそのDLCキャラクターがないため、代わりにアックスアーマーが表示されます。",
         "{0} spielt {1}. Diesen DLC-Charakter gibt es auf diesem PC nicht, du siehst an seiner Stelle Axe Armor.",
         "{0} joue {1}. Ce PC n'a pas ce personnage DLC : vous voyez Axe Armor à sa place.",
         "{0} juega con {1}. Este PC no tiene ese personaje DLC, así que ves a Axe Armor en su lugar.",
         "{0} gioca con {1}. Questo PC non ha quel personaggio DLC, quindi al suo posto vedi Axe Armor.")
HOD_TEXT(kPlaysMissing, kNotice,
         "{0} plays a character that isn't installed on this PC ({1}), so they can't be shown or played with here; if a stage starts with "
         "them playing it, you'll leave the game. Install it, or ask them to pick another.",
         "{0}さんのキャラクターはこのPCにインストールされていないため（{1}）、表示も一緒のプレイもできません。このままステージが始まると、ゲームから離脱します。インストールするか、別のキャラクターを選んでもらってください。",
         "{0} spielt einen Charakter, der auf diesem PC nicht installiert ist ({1}) und hier nicht gezeigt werden kann. Startet so eine "
         "Stage, verlässt du das Spiel. Installiere ihn oder bitte {0}, einen anderen zu wählen.",
         "{0} joue un personnage qui n'est pas installé sur ce PC ({1}) et ne peut pas être affiché ici. Si un niveau démarre ainsi, vous "
         "quitterez la partie. Installez-le, ou demandez à {0} d'en choisir un autre.",
         "{0} usa un personaje que no está instalado en este PC ({1}) y no se puede mostrar aquí. Si empieza una fase así, saldrás de la "
         "partida. Instálalo o pide a {0} que elija otro.",
         "{0} usa un personaggio che non è installato su questo PC ({1}) e non può essere mostrato qui. Se un livello parte così, lascerai "
         "la partita. Installalo o chiedi a {0} di sceglierne un altro.")

// (script mods: modsync_game.cpp)
HOD_TEXT(kTheMod, kNotice, "the mod \"{0}\"", "MOD「{0}」", "die Mod \"{0}\"", "le mod \"{0}\"", "el mod \"{0}\"", "la mod \"{0}\"")
HOD_TEXT(kLevelScript, kNotice, "a level's script", "レベルのスクリプト", "das Skript eines Levels", "le script d'un niveau",
         "el script de un nivel", "lo script di un livello")
HOD_TEXT(kTheyLackMod, kNotice,
         "{0} doesn't have {1} on, which you play with: what it does may look different for them. Ask them to install it or turn it on.",
         "{0}さんは、自分が使っている{1}をONにしていません。相手には違って見えることがあります。インストールするかONにしてもらってください。",
         "Bei {0} fehlt etwas, mit dem du spielst: {1}. Die Wirkung kann dort anders aussehen. Bitte {0}, es zu installieren oder "
         "einzuschalten.",
         "Il manque à {0} ce avec quoi vous jouez : {1}. L'effet peut y être différent. Demandez à {0} de l'installer ou de l'activer.",
         "A {0} le falta algo que tú usas: {1}. Allí puede verse distinto. Pide a {0} que lo instale o lo active.",
         "A {0} manca qualcosa che usi: {1}. Lì l'effetto può essere diverso. Chiedi a {0} di installare o attivare questo contenuto.")
HOD_TEXT(kYouLackMod, kNotice,
         "{0} plays with {1}, which isn't on here: what it does may look different. Install it or turn it on.",
         "{0}さんが使っている{1}は、このPCでONになっていません。違って見えることがあります。インストールするかONにしてください。",
         "{0} spielt mit etwas, das hier fehlt: {1}. Die Wirkung kann anders aussehen. Installiere es oder schalte es ein.",
         "{0} joue avec quelque chose qui manque ici : {1}. L'effet peut être différent. Installez-le ou activez-le.",
         "{0} usa algo que falta aquí: {1}. Puede verse distinto. Instálalo o actívalo.",
         "{0} usa qualcosa che qui manca: {1}. L'effetto può essere diverso. Installa o attiva questo contenuto.")

// (a joiner refused for its game mods, startup.cpp ModsText: the first of each pair, then what applies. {0}: titles)
HOD_TEXT(kModsNotHosts, kNotice, "You can't join: your game mods are not the host's.",
         "参加できません：ゲームのMODがホストと違います。", "Du kannst nicht beitreten: Deine Spiel-Mods sind andere als beim Host.",
         "Vous ne pouvez pas entrer : vos mods ne sont pas ceux de l'hôte.",
         "No puedes unirte: tus mods no son los del anfitrión.", "Non puoi partecipare: le tue mod non sono quelle dell'host.")
HOD_TEXT(kModsTurnOn, kNotice, "Turn on: {0}.", "ONにするMOD：{0}。", "Einschalten: {0}.", "À activer : {0}.", "Activa: {0}.", "Attiva: {0}.")
HOD_TEXT(kModsTurnOff, kNotice, "Turn off: {0}.", "OFFにするMOD：{0}。", "Ausschalten: {0}.", "À désactiver : {0}.", "Desactiva: {0}.",
         "Disattiva: {0}.")
HOD_TEXT(kModsOther, kNotice, "Another version or other settings: {0}.", "バージョンか設定が違うMOD：{0}。",
         "Andere Version oder andere Einstellungen: {0}.", "Autre version ou autres réglages : {0}.",
         "Otra versión u otros ajustes: {0}.", "Altra versione o altre impostazioni: {0}.")
HOD_TEXT(kModsHowTo, kNotice, "The Online window of HoD Tools (Mod Loader) can set them like the host's.",
         "HoD Tools（Mod Loader）のOnline画面で、ホストと同じ設定にできます。",
         "Im Online-Fenster von HoD Tools (Mod Loader) kannst du sie wie beim Host einstellen.",
         "La fenêtre Online de HoD Tools (Mod Loader) peut les régler comme chez l'hôte.",
         "La ventana Online de HoD Tools (Mod Loader) puede ponerlos como los del anfitrión.",
         "La finestra Online di HoD Tools (Mod Loader) può impostarle come quelle dell'host.")
HOD_TEXT(kModsNotYours, kNotice, "can't join, because their game mods are not yours.", "ゲームのMODが自分と違うため、参加できませんでした。",
         "kann nicht beitreten: Die Spiel-Mods sind andere als deine.", "ne peut pas entrer : ses mods ne sont pas les vôtres.",
         "no puede unirse: sus mods no son los tuyos.", "non può partecipare: le sue mod non sono le tue.")
HOD_TEXT(kModsTheyNeed, kNotice, "They must turn on: {0}.", "相手がONにするMOD：{0}。", "Dort einschalten: {0}.", "À activer chez ce joueur : {0}.",
         "Debe activar: {0}.", "Deve attivare: {0}.")
HOD_TEXT(kModsTheyDrop, kNotice, "They must turn off: {0}.", "相手がOFFにするMOD：{0}。", "Dort ausschalten: {0}.",
         "À désactiver chez ce joueur : {0}.", "Debe desactivar: {0}.", "Deve disattivare: {0}.")

// ---- mod characters the game can't take (chars/table_build.cpp RefusedTexts)
HOD_TEXT(kCharNoId, kNotice,
         "Can't be played: {0}. Its mod doesn't say which character this is, and playing it could damage your save. Install the "
         "mod again with HoD Tools (Mod Loader). If that doesn't help, ask its author for a new version.",
         "使えないキャラクター：{0}。どのキャラクターかがMODに書かれていないため、使うとセーブデータが壊れるおそれがあります。HoD Tools（Mod Loader）でMODを"
         "インストールし直してください。それでも直らないときは、作者に新しい版を頼んでください。",
         "Nicht spielbar: {0}. Der Mod gibt nicht an, welcher Charakter das ist, und mit ihm könnten deine Speicherdaten beschädigt "
         "werden. Installiere den Mod mit HoD Tools (Mod Loader) neu. Hilft das nicht, bitte den Autor um eine neue Version.",
         "Injouable : {0}. Le mod n'indique pas de quel personnage il s'agit, et y jouer pourrait abîmer votre sauvegarde. "
         "Réinstallez le mod avec HoD Tools (Mod Loader). Si cela ne suffit pas, demandez une nouvelle version à son auteur.",
         "No se puede jugar con: {0}. El mod no indica qué personaje es, y usarlo podría dañar tus datos guardados. Instala el "
         "mod otra vez con HoD Tools (Mod Loader). Si no basta, pide una versión nueva a su autor.",
         "Non utilizzabile: {0}. La mod non indica di quale personaggio si tratta, e usarlo potrebbe danneggiare il salvataggio. "
         "Installa di nuovo la mod con HoD Tools (Mod Loader). Se non basta, chiedi all'autore una nuova versione.")
HOD_TEXT(kCharTwice, kNotice,
         "Installed twice: {0}. The game uses the one from {1} and leaves out the one from {2}. Turn one of the two mods off.",
         "二重にインストールされています：{0}。{1}のものを使い、{2}のものは使いません。どちらかのMODをOFFにしてください。",
         "Doppelt installiert: {0}. Das Spiel nimmt die Version aus {1} und lässt die aus {2} weg. Schalte einen der beiden Mods aus.",
         "Installé deux fois : {0}. Le jeu utilise la version de {1} et ignore celle de {2}. Désactivez l'un des deux mods.",
         "Instalado dos veces: {0}. El juego usa el de {1} y omite el de {2}. Desactiva uno de los dos mods.",
         "Installato due volte: {0}. Il gioco usa quello di {1} e tralascia quello di {2}. Disattiva una delle due mod.")

// ---- Sound Settings: who hears the characters' fighting lines (sound_page.cpp, ports/voices.h)
HOD_TEXT(kVoices, kSoundRow, "Character voices", "キャラボイス", "Charakterstimmen", "Voix personnages", "Voces personajes",
         "Voci personaggi")
HOD_TEXT(kVoicesDefault, kSoundValue, "Default", "標準", "Standard", "Par défaut", "Predeterminadas", "Predefinite")
HOD_TEXT(kVoicesLocal, kSoundValue, "Local", "ローカル", "In der Nähe", "À proximité", "Cercanas", "Vicine")
HOD_TEXT(kVoicesEverywhere, kSoundValue, "Everywhere", "全体", "Überall", "Partout", "En todas partes", "Ovunque")
HOD_TEXT(kVoicesDefaultHelp, kHelp, "Voices in a fight are heard as in the original game.",
         "標準：もとのゲームと同じです", "Stimmen im Kampf wie im Originalspiel.", "Au combat, les voix comme dans le jeu d'origine.",
         "En combate, las voces como en el juego original.", "In battaglia, le voci come nel gioco originale.")
HOD_TEXT(kVoicesLocalHelp, kHelp, "Voices in a fight get quieter with the distance.",
         "ボイスは遠いほどきこえにくくなります", "Stimmen im Kampf werden mit der Entfernung leiser.",
         "Au combat, les voix s'affaiblissent avec la distance.", "En combate, las voces se oyen menos de lejos.",
         "In battaglia, le voci si affievoliscono da lontano.")
HOD_TEXT(kVoicesEverywhereHelp, kHelp, "Voices in a fight are as loud on the whole map.",
         "ボイスはどこにいても同じ音量です", "Stimmen im Kampf sind auf der ganzen Karte gleich laut.",
         "Au combat, les voix s'entendent sur toute la carte.", "En combate, las voces se oyen en todo el mapa.",
         "In battaglia, le voci si sentono su tutta la mappa.")
// ---- Sound Settings: the help line on the chapters' music, whose own row "Music Settings" is gone (ports/sound_page_game.cpp)
HOD_TEXT(kChapterMusicHelp, kHelp, "Press A to choose the music of each chapter you have cleared.",
         "Ａボタン：クリアしたチャプターの曲を選びます", "Mit A die Musik jedes geschafften Kapitels wählen.",
         "Appuyez sur A pour choisir la musique des chapitres terminés.", "Pulsa A para elegir la música de los capítulos superados.",
         "Premi A per scegliere la musica dei capitoli completati.")
// ---- Sound Settings: the game's own row "Play All SFX", whose label shares its line with the value now. Its texts in four
// languages are up to twice as wide as the room there ("Riproduci tutti gli effetti audio"); English and Japanese are the game's.
HOD_TEXT(kPlayAllSfx, kSoundRow, "Play All SFX", "効果音全再生", "Alle Effekte", "Tous les effets", "Todos los efectos",
         "Tutti gli effetti")
// ---- Sound Settings: the output device (sound_page.cpp, ports/sound_page_game.cpp)
HOD_TEXT(kSoundDevice, kSoundRow, "Output device", "出力先", "Ausgabegerät", "Sortie audio", "Salida de audio", "Uscita audio")
HOD_TEXT(kSoundDefault, kSoundValue, "Default", "標準", "Standard", "Par défaut", "Predeterminada", "Predefinita")
HOD_TEXT(kSoundDeviceNumber, kSoundValue, "Device {0}", "機器{0}", "Gerät {0}", "Appareil {0}", "Dispositivo {0}", "Dispositivo {0}")
HOD_TEXT(kSoundDeviceUnknown, kSoundValue, "Another device", "ほかの機器", "Anderes Gerät", "Autre appareil", "Otro dispositivo",
         "Altro dispositivo")
HOD_TEXT(kSoundDeviceHelp, kHelp, "Where the sound plays. Default: the device your system uses.",
         "音を出す機器です。標準：システムと同じ機器", "Wo der Ton läuft. Standard: das Gerät deines Systems.",
         "Où sort le son. Par défaut : l'appareil du système.", "Dónde suena. Predeterminada: la del sistema.",
         "Dove esce il suono. Predefinita: quella del sistema.")
HOD_TEXT(kSoundDeviceGoneHelp, kHelp, "This device isn't connected. The default one plays until it is back.",
         "この機器は未接続です。戻るまで標準の機器で鳴らします", "Nicht angeschlossen. Bis es zurück ist, läuft das Standardgerät.",
         "Non connectée. L'appareil par défaut joue en attendant.", "No está conectada. Mientras tanto suena la predeterminada.",
         "Non è collegata. Intanto suona quella predefinita.")
HOD_TEXT(kSoundDeviceFailedHelp, kHelp, "This device doesn't start. The default one plays; the game tries again.",
         "この機器を使えません。標準の機器で鳴らし、再試行します", "Startet nicht. Das Standardgerät läuft, neuer Versuch folgt.",
         "Ne démarre pas. L'appareil par défaut joue, nouvel essai bientôt.",
         "No arranca. Suena la predeterminada y se volverá a probar.", "Non parte. Suona quella predefinita, si riproverà.")
HOD_TEXT(kSoundDeviceFixedHelp, kHelp, "This copy of the game was started with its own device.",
         "このゲームは専用の機器を指定して起動しました", "Diese Kopie wurde mit einem eigenen Gerät gestartet.",
         "Cette copie du jeu a été lancée avec son propre appareil.", "Esta copia del juego se inició con su propia salida.",
         "Questa copia del gioco è partita con una sua uscita.")
HOD_TEXT(kNextChapterMissing, kNotice, "The chapter that comes next isn't installed. Add its level in HoD Tools (Mod Loader).",
         "次の章がインストールされていません。HoD Tools（Mod Loader）でレベルを追加してください。",
         "Das nächste Kapitel ist nicht installiert. Füge sein Level in HoD Tools (Mod Loader) hinzu.",
         "Le chapitre suivant n'est pas installé. Ajoutez son niveau dans HoD Tools (Mod Loader).",
         "El capítulo siguiente no está instalado. Añade su nivel en HoD Tools (Mod Loader).",
         "Il capitolo successivo non è installato. Aggiungi il suo livello in HoD Tools (Mod Loader).")
HOD_TEXT(kNextChapterPlayerLacks, kNotice, "The next chapter doesn't start: {0} doesn't have it, or has another version of it.",
         "次の章は始まりません。{0}さんが持っていないか、別のバージョンを持っています。",
         "Das nächste Kapitel startet nicht: {0} hat es nicht oder hat eine andere Version davon.",
         "Le chapitre suivant ne démarre pas : {0} ne l'a pas ou en a une autre version.",
         "El capítulo siguiente no empieza: {0} no lo tiene o tiene otra versión.",
         "Il capitolo successivo non parte: {0} non ce l'ha o ne ha un'altra versione.")
HOD_TEXT(kNextChapterHint, kHelp, "The next chapter comes now. Press B for the menus.",
         "次の章へ進みます。Bでメニューに戻ります",
         "Jetzt folgt das nächste Kapitel. B: zurück zu den Menüs.",
         "Le chapitre suivant va commencer. B : retour aux menus.",
         "Ahora sigue el próximo capítulo. B: volver a los menús.",
         "Ora segue il prossimo capitolo. B: torna ai menu.")
