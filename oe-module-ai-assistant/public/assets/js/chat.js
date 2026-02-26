(function () {
    'use strict';

    var Chat = {
        elements: {},

        init: function () {
            this.elements.container = document.getElementById('ai-chat-messages');
            this.elements.input = document.getElementById('ai-chat-input');
            this.elements.sendBtn = document.getElementById('ai-chat-send');
            this.elements.csrf = document.getElementById('ai-csrf-token');
            this.elements.pid = document.getElementById('ai-patient-pid');
            this.elements.webroot = document.getElementById('ai-webroot');

            if (!this.elements.container) return;

            this.ajaxUrl = this.elements.webroot.value
                + '/interface/modules/custom_modules/oe-module-ai-assistant/public/ajax.php';

            this.bindEvents();
        },

        bindEvents: function () {
            var self = this;
            this.elements.sendBtn.addEventListener('click', function () { self.sendMessage(); });
            this.elements.input.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    self.sendMessage();
                }
            });
        },

        sendMessage: function () {
            var message = this.elements.input.value.trim();
            if (!message) return;

            this.appendMessage('user', message);
            this.elements.input.value = '';
            this.elements.sendBtn.disabled = true;
            this.appendMessage('assistant', '<i class="fa fa-spinner fa-spin"></i> Thinking...', 'ai-loading-msg', true);

            if (typeof top.restoreSession === 'function') {
                top.restoreSession();
            }

            var formData = new FormData();
            formData.append('action', 'chat');
            formData.append('message', message);
            formData.append('csrf_token_form', this.elements.csrf.value);

            var self = this;
            fetch(this.ajaxUrl, { method: 'POST', body: formData })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    var loader = document.getElementById('ai-loading-msg');
                    if (loader) loader.remove();

                    if (data.success) {
                        self.appendMessage('assistant', data.response);
                    } else {
                        self.appendMessage('error', data.error || 'Unknown error');
                    }
                })
                .catch(function (err) {
                    var loader = document.getElementById('ai-loading-msg');
                    if (loader) loader.remove();
                    self.appendMessage('error', 'Network error: ' + err.message);
                })
                .finally(function () {
                    self.elements.sendBtn.disabled = false;
                    self.elements.input.focus();
                });
        },

        formatMarkdown: function (text) {
            // Escape HTML
            var escaped = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
            // Bold: **text**
            escaped = escaped.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
            // Headers
            escaped = escaped.replace(/^### (.+)$/gm, '<h6 style="margin:8px 0 4px;font-weight:600;">$1</h6>');
            escaped = escaped.replace(/^## (.+)$/gm, '<h5 style="margin:10px 0 4px;font-weight:600;">$1</h5>');

            // Process line by line to build proper lists
            var lines = escaped.split('\n');
            var result = [];
            var inList = false;
            for (var i = 0; i < lines.length; i++) {
                var line = lines[i];
                var bulletMatch = line.match(/^[\-\*] (.+)$/);
                var numberMatch = line.match(/^\d+\. (.+)$/);
                if (bulletMatch) {
                    if (!inList) { result.push('<ul style="margin:4px 0;padding-left:20px;">'); inList = true; }
                    result.push('<li>' + bulletMatch[1] + '</li>');
                } else if (numberMatch) {
                    if (!inList) { result.push('<ol style="margin:4px 0;padding-left:20px;">'); inList = true; }
                    result.push('<li>' + numberMatch[1] + '</li>');
                } else {
                    if (inList) {
                        // Close whichever list is open
                        var lastOpen = result.join('').lastIndexOf('<ol') > result.join('').lastIndexOf('<ul') ? '</ol>' : '</ul>';
                        result.push(lastOpen);
                        inList = false;
                    }
                    if (line.trim() === '') {
                        result.push('<br>');
                    } else {
                        result.push(line + '<br>');
                    }
                }
            }
            if (inList) {
                var lastOpen2 = result.join('').lastIndexOf('<ol') > result.join('').lastIndexOf('<ul') ? '</ol>' : '</ul>';
                result.push(lastOpen2);
            }

            var html = result.join('\n');
            // Remove trailing <br>
            html = html.replace(/(<br>\s*)+$/, '');
            return html;
        },

        appendMessage: function (role, text, id, rawHtml) {
            // Remove placeholder on first real message
            var placeholder = this.elements.container.querySelector('p[style*="italic"]');
            if (placeholder) placeholder.remove();

            var div = document.createElement('div');
            div.style.marginBottom = '8px';
            div.style.padding = '8px 12px';
            div.style.borderRadius = '6px';
            div.style.wordWrap = 'break-word';
            if (id) div.id = id;

            if (role === 'user') {
                div.style.background = '#e3f2fd';
                div.style.textAlign = 'right';
                div.textContent = text;
            } else if (role === 'assistant') {
                div.style.background = '#f5f5f5';
                div.innerHTML = rawHtml ? text : this.formatMarkdown(text);
            } else {
                div.style.background = '#ffebee';
                div.style.color = '#c62828';
                div.textContent = text;
            }

            this.elements.container.appendChild(div);
            this.elements.container.scrollTop = this.elements.container.scrollHeight;
        }
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () { Chat.init(); });
    } else {
        Chat.init();
    }
})();
