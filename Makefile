VERSION ?= 1.0.0
PREFIX  ?= /usr

.PHONY: deb clean install uninstall check

deb:
	./build-deb.sh $(VERSION)

check:
	python3 -m py_compile translator.py && echo compile-ok
	bash -n packaging/hotkeys-hook packaging/postinst packaging/prerm
	bash -n scripts/*.sh

install:
	install -d $(DESTDIR)$(PREFIX)/lib/translate-tool $(DESTDIR)$(PREFIX)/bin
	install -m 755 translator.py packaging/hotkeys-hook $(DESTDIR)$(PREFIX)/lib/translate-tool/
	install -m 755 packaging/translate-tool $(DESTDIR)$(PREFIX)/bin/translate-tool
	install -d $(DESTDIR)$(PREFIX)/share/applications $(DESTDIR)/etc/xdg/autostart
	install -m 644 packaging/translate-tool.desktop $(DESTDIR)$(PREFIX)/share/applications/
	install -m 644 packaging/autostart.desktop $(DESTDIR)/etc/xdg/autostart/translate-tool.desktop

uninstall:
	rm -rf $(DESTDIR)$(PREFIX)/lib/translate-tool $(DESTDIR)$(PREFIX)/bin/translate-tool \
	       $(DESTDIR)$(PREFIX)/share/applications/translate-tool.desktop \
	       $(DESTDIR)/etc/xdg/autostart/translate-tool.desktop

clean:
	rm -rf build __pycache__ dist/*.deb
