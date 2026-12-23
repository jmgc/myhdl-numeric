install:
	python setup.py install

localinstall:
	python setup.py install --home=$(HOME)

docs:
	tox -e docs

livedocs:
	tox -e livedocs

release:
	- rm MANIFEST 
	- rm CHANGELOG.txt
	hg glog > CHANGELOG.txt
	python setup.py sdist 
