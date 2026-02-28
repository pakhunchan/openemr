(function () {
    'use strict';

    var ChatUI = {
        elements: {},
        messageTimestamps: [],

        init: function () {
            this.elements.messagesWrap = document.querySelector('.chat-messages-wrap');
            this.elements.messagesContainer = document.getElementById('chat-messages');
            this.elements.input = document.getElementById('chat-input');
            this.elements.sendBtn = document.getElementById('chat-send');
            this.elements.welcome = document.getElementById('chat-welcome');
            this.elements.scrollBtn = document.getElementById('scroll-to-bottom');
            this.elements.csrf = document.getElementById('ai-csrf-token');
            this.elements.pid = document.getElementById('ai-patient-pid');
            this.elements.webroot = document.getElementById('ai-webroot');

            if (!this.elements.messagesContainer) return;

            this.ajaxUrl = this.elements.webroot.value
                + '/interface/modules/custom_modules/oe-module-ai-assistant/public/ajax.php';

            this.bindEvents();
            this.startTimestampUpdater();
        },

        bindEvents: function () {
            var self = this;

            // Send button
            this.elements.sendBtn.addEventListener('click', function () {
                self.sendMessage();
            });

            // Textarea keyboard
            this.elements.input.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    self.sendMessage();
                }
            });

            // Auto-resize + toggle send button
            this.elements.input.addEventListener('input', function () {
                self.autoResize();
                self.toggleSendButton();
            });

            // Suggestion chips
            var suggestions = document.querySelectorAll('.chat-suggestion');
            for (var i = 0; i < suggestions.length; i++) {
                suggestions[i].addEventListener('click', function () {
                    self.elements.input.value = this.textContent;
                    self.toggleSendButton();
                    self.sendMessage();
                });
            }

            // Scroll to bottom button
            this.elements.scrollBtn.addEventListener('click', function () {
                self.scrollToBottom();
            });

            // Scroll observer for scroll-to-bottom visibility
            this.elements.messagesWrap.addEventListener('scroll', function () {
                self.updateScrollButton();
            });

            // Delegate copy and feedback buttons
            this.elements.messagesContainer.addEventListener('click', function (e) {
                var btn = e.target.closest('.copy-btn');
                if (btn) {
                    self.handleCopyMessage(btn);
                    return;
                }
                var codeBtn = e.target.closest('.copy-code-btn');
                if (codeBtn) {
                    self.handleCopyCode(codeBtn);
                    return;
                }
                var fbBtn = e.target.closest('.feedback-btn');
                if (fbBtn) {
                    self.handleFeedback(fbBtn);
                }
            });
        },

        toggleSendButton: function () {
            this.elements.sendBtn.disabled = !this.elements.input.value.trim();
        },

        autoResize: function () {
            var el = this.elements.input;
            el.style.height = 'auto';
            el.style.height = Math.min(el.scrollHeight, 120) + 'px';
        },

        resetInput: function () {
            this.elements.input.value = '';
            this.elements.input.style.height = '40px';
            this.toggleSendButton();
        },

        isNearBottom: function () {
            var wrap = this.elements.messagesWrap;
            return wrap.scrollTop + wrap.clientHeight >= wrap.scrollHeight - 100;
        },

        updateScrollButton: function () {
            if (this.isNearBottom()) {
                this.elements.scrollBtn.classList.remove('visible');
            } else {
                this.elements.scrollBtn.classList.add('visible');
            }
        },

        scrollToBottom: function () {
            this.elements.messagesWrap.scrollTo({
                top: this.elements.messagesWrap.scrollHeight,
                behavior: 'smooth'
            });
        },

        sendMessage: function () {
            var message = this.elements.input.value.trim();
            if (!message) return;

            // Hide welcome
            if (this.elements.welcome) {
                this.elements.welcome.classList.add('d-none');
            }

            // Append user message
            this.appendMessage('user', message);

            // Reset input
            this.resetInput();
            this.elements.sendBtn.disabled = true;
            this.setSendButtonLoading(true);

            // Show typing indicator
            this.showTypingIndicator();

            // Restore session
            if (typeof top.restoreSession === 'function') {
                top.restoreSession();
            }

            // Send request
            var formData = new FormData();
            formData.append('action', 'chat');
            formData.append('message', message);
            formData.append('csrf_token_form', this.elements.csrf.value);

            var self = this;
            fetch(this.ajaxUrl, { method: 'POST', body: formData })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    self.removeTypingIndicator();
                    if (data.success) {
                        self.appendMessage('assistant', data.response, data.run_id);
                    } else {
                        self.appendMessage('error', data.error || 'Unknown error');
                    }
                })
                .catch(function (err) {
                    self.removeTypingIndicator();
                    self.appendMessage('error', 'Network error: ' + err.message);
                })
                .finally(function () {
                    self.elements.sendBtn.disabled = false;
                    self.setSendButtonLoading(false);
                    self.toggleSendButton();
                    self.elements.input.focus();
                });
        },

        setSendButtonLoading: function (loading) {
            var icon = this.elements.sendBtn.querySelector('i');
            if (loading) {
                icon.className = 'fas fa-spinner fa-spin';
            } else {
                icon.className = 'fas fa-paper-plane';
            }
        },

        showTypingIndicator: function () {
            var typing = document.createElement('div');
            typing.className = 'chat-typing';
            typing.id = 'chat-typing-indicator';
            typing.innerHTML =
                '<div class="chat-typing__avatar"><i class="fas fa-robot"></i></div>' +
                '<div class="chat-typing__bubble">' +
                    '<span class="chat-typing__dot"></span>' +
                    '<span class="chat-typing__dot"></span>' +
                    '<span class="chat-typing__dot"></span>' +
                '</div>';
            this.elements.messagesContainer.appendChild(typing);
            this.scrollToBottom();
        },

        removeTypingIndicator: function () {
            var typing = document.getElementById('chat-typing-indicator');
            if (typing) typing.remove();
        },

        appendMessage: function (role, text, runId) {
            var nearBottom = this.isNearBottom();
            var now = new Date();

            var msg = document.createElement('div');
            msg.className = 'chat-msg chat-msg--' + role + ' chat-msg--entering';
            if (runId) {
                msg.setAttribute('data-run-id', runId);
            }

            // Avatar
            var avatar = document.createElement('div');
            avatar.className = 'chat-msg__avatar';
            if (role === 'user') {
                avatar.innerHTML = '<i class="fas fa-user"></i>';
            } else if (role === 'assistant') {
                avatar.innerHTML = '<i class="fas fa-robot"></i>';
            } else {
                avatar.innerHTML = '<i class="fas fa-exclamation-triangle"></i>';
            }

            // Bubble
            var bubble = document.createElement('div');
            bubble.className = 'chat-msg__bubble';

            if (role === 'user') {
                bubble.textContent = text;
            } else if (role === 'assistant') {
                bubble.innerHTML = this.renderMarkdown(text);
            } else {
                bubble.innerHTML = '<i class="fas fa-exclamation-circle error-icon"></i>' +
                    this.escapeHtml(text);
            }

            // Meta row
            var meta = document.createElement('div');
            meta.className = 'chat-msg__meta';

            var timestamp = document.createElement('span');
            timestamp.className = 'chat-msg__time';
            timestamp.setAttribute('data-time', now.toISOString());
            timestamp.textContent = 'Just now';
            meta.appendChild(timestamp);
            this.messageTimestamps.push(timestamp);

            if (role === 'assistant') {
                var copyBtn = document.createElement('button');
                copyBtn.className = 'copy-btn';
                copyBtn.title = 'Copy message';
                copyBtn.innerHTML = '<i class="fas fa-copy"></i>';
                meta.appendChild(copyBtn);

                var feedbackGroup = document.createElement('span');
                feedbackGroup.className = 'feedback-group';

                var thumbsUp = document.createElement('button');
                thumbsUp.className = 'feedback-btn';
                thumbsUp.title = 'Good response';
                thumbsUp.setAttribute('data-score', '1');
                thumbsUp.innerHTML = '<i class="far fa-thumbs-up"></i>';
                feedbackGroup.appendChild(thumbsUp);

                var thumbsDown = document.createElement('button');
                thumbsDown.className = 'feedback-btn';
                thumbsDown.title = 'Bad response';
                thumbsDown.setAttribute('data-score', '0');
                thumbsDown.innerHTML = '<i class="far fa-thumbs-down"></i>';
                feedbackGroup.appendChild(thumbsDown);

                meta.appendChild(feedbackGroup);
            }

            bubble.appendChild(meta);

            // Assemble
            msg.appendChild(avatar);
            msg.appendChild(bubble);

            this.elements.messagesContainer.appendChild(msg);

            // Auto scroll if near bottom
            if (nearBottom) {
                this.scrollToBottom();
            }
            this.updateScrollButton();
        },

        handleCopyMessage: function (btn) {
            var bubble = btn.closest('.chat-msg__bubble');
            if (!bubble) return;

            // Get text content excluding the meta row
            var clone = bubble.cloneNode(true);
            var metaEl = clone.querySelector('.chat-msg__meta');
            if (metaEl) metaEl.remove();
            var text = clone.textContent || clone.innerText;

            this.copyToClipboard(text.trim(), btn);
        },

        handleCopyCode: function (btn) {
            var codeBlock = btn.closest('.code-block');
            if (!codeBlock) return;
            var code = codeBlock.querySelector('code');
            if (!code) return;

            this.copyToClipboard(code.textContent, btn);
        },

        handleFeedback: function (btn) {
            var msgEl = btn.closest('.chat-msg');
            if (!msgEl) return;
            var runId = msgEl.getAttribute('data-run-id');
            if (!runId) return;

            var score = parseInt(btn.getAttribute('data-score'), 10);
            var meta = btn.closest('.chat-msg__meta');
            var buttons = meta.querySelectorAll('.feedback-btn');

            // Highlight selected (filled icon + color), dim the other, disable both
            for (var i = 0; i < buttons.length; i++) {
                buttons[i].disabled = true;
                if (buttons[i] === btn) {
                    buttons[i].classList.add('feedback-btn--selected');
                    buttons[i].classList.add(score === 1 ? 'feedback-btn--up' : 'feedback-btn--down');
                    // Replace with solid (filled) icon
                    btn.innerHTML = score === 1
                        ? '<i class="fas fa-thumbs-up"></i>'
                        : '<i class="fas fa-thumbs-down"></i>';
                }
            }

            // Fire-and-forget POST
            var formData = new FormData();
            formData.append('action', 'feedback');
            formData.append('run_id', runId);
            formData.append('score', score);
            formData.append('csrf_token_form', this.elements.csrf.value);

            fetch(this.ajaxUrl, { method: 'POST', body: formData });
        },

        copyToClipboard: function (text, btn) {
            var icon = btn.querySelector('i');
            var origClass = icon.className;

            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(text).then(function () {
                    icon.className = 'fas fa-check';
                    setTimeout(function () { icon.className = origClass; }, 2000);
                });
            } else {
                // Fallback
                var textarea = document.createElement('textarea');
                textarea.value = text;
                textarea.style.position = 'fixed';
                textarea.style.opacity = '0';
                document.body.appendChild(textarea);
                textarea.select();
                try {
                    document.execCommand('copy');
                    icon.className = 'fas fa-check';
                    setTimeout(function () { icon.className = origClass; }, 2000);
                } catch (e) {
                    // Silently fail
                }
                document.body.removeChild(textarea);
            }
        },

        escapeHtml: function (text) {
            var div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        },

        renderMarkdown: function (text) {
            // Escape HTML
            var s = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

            // Fenced code blocks
            s = s.replace(/```(\w*)\n([\s\S]*?)```/g, function (match, lang, code) {
                var label = lang || 'code';
                return '<div class="code-block"><div class="code-header"><span>' +
                    label +
                    '</span><button class="copy-code-btn" title="Copy code"><i class="fas fa-copy"></i> Copy</button></div>' +
                    '<pre><code>' + code.replace(/^\n+|\n+$/g, '') + '</code></pre></div>';
            });

            // Inline code (but not inside code blocks)
            s = s.replace(/`([^`\n]+)`/g, '<code>$1</code>');

            // Bold
            s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');

            // Italic (single *)
            s = s.replace(/(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)/g, '<em>$1</em>');

            // Links
            s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g,
                '<a href="$2" target="_blank" rel="noopener">$1</a>');

            // Horizontal rules
            s = s.replace(/^---$/gm, '<hr>');

            // Process blocks line by line
            var lines = s.split('\n');
            var result = [];
            var listStack = []; // stack of {type, indent} for nested lists
            var inTable = false;
            var tableRows = [];
            var inCodeBlock = false;

            function closeListsToDepth(depth) {
                while (listStack.length > 0 && listStack[listStack.length - 1].indent >= depth) {
                    var top = listStack.pop();
                    result.push(top.type === 'ul' ? '</ul>' : '</ol>');
                }
            }

            function closeAllLists() {
                while (listStack.length > 0) {
                    var top = listStack.pop();
                    result.push(top.type === 'ul' ? '</ul>' : '</ol>');
                }
            }

            for (var i = 0; i < lines.length; i++) {
                var line = lines[i];

                // Track code blocks (already rendered, skip processing)
                if (line.indexOf('<div class="code-block">') !== -1) {
                    inCodeBlock = true;
                }
                if (inCodeBlock) {
                    result.push(line);
                    if (line.indexOf('</div>') !== -1 && line.indexOf('</pre>') !== -1) {
                        inCodeBlock = false;
                    }
                    continue;
                }

                // Tables
                if (line.match(/^\|(.+)\|$/)) {
                    if (!inTable) {
                        inTable = true;
                        tableRows = [];
                    }
                    // Skip separator row
                    if (line.match(/^\|[\s\-:|]+\|$/)) continue;
                    tableRows.push(line);
                    continue;
                } else if (inTable) {
                    result.push(this.buildTable(tableRows));
                    inTable = false;
                    tableRows = [];
                }

                // Headers
                var headerMatch = line.match(/^(#{1,6})\s+(.+)$/);
                if (headerMatch) {
                    closeAllLists();
                    var level = headerMatch[1].length;
                    result.push('<h' + level + '>' + headerMatch[2] + '</h' + level + '>');
                    continue;
                }

                // Blockquotes
                var quoteMatch = line.match(/^&gt;\s?(.*)$/);
                if (quoteMatch) {
                    closeAllLists();
                    result.push('<blockquote>' + quoteMatch[1] + '</blockquote>');
                    continue;
                }

                // Unordered list (with indentation support)
                var ulMatch = line.match(/^(\s*)([\-\*])\s+(.+)$/);
                if (ulMatch) {
                    var indent = ulMatch[1].length;
                    var content = ulMatch[3];

                    if (listStack.length === 0) {
                        // Start new top-level list
                        result.push('<ul>');
                        listStack.push({ type: 'ul', indent: indent });
                    } else {
                        var currentIndent = listStack[listStack.length - 1].indent;
                        if (indent > currentIndent) {
                            // Deeper nesting — open sub-list
                            result.push('<ul>');
                            listStack.push({ type: 'ul', indent: indent });
                        } else if (indent < currentIndent) {
                            // Dedent — close lists back to matching level
                            closeListsToDepth(indent + 1);
                            // If no matching level exists, open a new one
                            if (listStack.length === 0 || listStack[listStack.length - 1].type !== 'ul') {
                                result.push('<ul>');
                                listStack.push({ type: 'ul', indent: indent });
                            }
                        }
                        // Same indent and same type — just add item
                    }
                    result.push('<li>' + content + '</li>');
                    continue;
                }

                // Ordered list (with indentation support)
                var olMatch = line.match(/^(\s*)\d+\.\s+(.+)$/);
                if (olMatch) {
                    var indent = olMatch[1].length;
                    var content = olMatch[2];

                    if (listStack.length === 0) {
                        result.push('<ol>');
                        listStack.push({ type: 'ol', indent: indent });
                    } else {
                        var currentIndent = listStack[listStack.length - 1].indent;
                        if (indent > currentIndent) {
                            result.push('<ol>');
                            listStack.push({ type: 'ol', indent: indent });
                        } else if (indent < currentIndent) {
                            closeListsToDepth(indent + 1);
                            if (listStack.length === 0 || listStack[listStack.length - 1].type !== 'ol') {
                                result.push('<ol>');
                                listStack.push({ type: 'ol', indent: indent });
                            }
                        }
                    }
                    result.push('<li>' + content + '</li>');
                    continue;
                }

                // Close lists if non-list, non-empty line
                if (listStack.length > 0 && line.trim() !== '') {
                    closeAllLists();
                }

                // <hr> pass through
                if (line === '<hr>') {
                    result.push(line);
                    continue;
                }

                // Empty line = paragraph break
                if (line.trim() === '') {
                    if (listStack.length > 0) {
                        // Allow blank lines within lists
                        continue;
                    }
                    result.push('</p><p>');
                    continue;
                }

                result.push(line);
            }

            // Close open structures
            closeAllLists();
            if (inTable) {
                result.push(this.buildTable(tableRows));
            }

            var html = '<p>' + result.join('\n') + '</p>';

            // Clean up empty paragraphs
            html = html.replace(/<p>\s*<\/p>/g, '');
            html = html.replace(/<p>\s*(<h[1-6]>)/g, '$1');
            html = html.replace(/(<\/h[1-6]>)\s*<\/p>/g, '$1');
            html = html.replace(/<p>\s*(<ul>|<ol>|<blockquote>|<hr>|<div class="code-block">)/g, '$1');
            html = html.replace(/(<\/ul>|<\/ol>|<\/blockquote>|<\/div>)\s*<\/p>/g, '$1');
            html = html.replace(/<p>\s*(<table)/g, '$1');
            html = html.replace(/(<\/table>)\s*<\/p>/g, '$1');

            return html;
        },

        buildTable: function (rows) {
            if (rows.length === 0) return '';

            var html = '<table><thead><tr>';
            var headerCells = rows[0].split('|').filter(function (c) { return c.trim(); });
            for (var h = 0; h < headerCells.length; h++) {
                html += '<th>' + headerCells[h].trim() + '</th>';
            }
            html += '</tr></thead><tbody>';

            for (var r = 1; r < rows.length; r++) {
                html += '<tr>';
                var cells = rows[r].split('|').filter(function (c) { return c.trim(); });
                for (var c = 0; c < cells.length; c++) {
                    html += '<td>' + cells[c].trim() + '</td>';
                }
                html += '</tr>';
            }

            html += '</tbody></table>';
            return html;
        },

        // Timestamp utilities
        getRelativeTime: function (date) {
            var now = new Date();
            var diff = Math.floor((now - date) / 1000);

            if (diff < 60) return 'Just now';
            if (diff < 120) return '1m ago';
            if (diff < 3600) return Math.floor(diff / 60) + 'm ago';
            if (diff < 7200) return '1h ago';
            if (diff < 86400) return Math.floor(diff / 3600) + 'h ago';
            return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        },

        startTimestampUpdater: function () {
            var self = this;
            setInterval(function () {
                for (var i = 0; i < self.messageTimestamps.length; i++) {
                    var el = self.messageTimestamps[i];
                    var time = el.getAttribute('data-time');
                    if (time) {
                        el.textContent = self.getRelativeTime(new Date(time));
                    }
                }
            }, 30000);
        }
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () { ChatUI.init(); });
    } else {
        ChatUI.init();
    }
})();
