precommit:
	npm run lint
	npm run types
	npm audit

requirements:
	npm ci

build:
	rm -rf ./dist ./dist-frontend-base
	./node_modules/.bin/fedx-scripts babel src --out-dir dist --source-maps --extensions '.js,.jsx,.ts,.tsx' --ignore '**/*.test.jsx,**/*.test.js,**/*.test.ts,**/*.test.tsx,**/setupTest.js,**/setupTest.ts' --copy-files
	@find dist -name '*.test.*' -delete
	./node_modules/.bin/tsc -p tsconfig.build.json --emitDeclarationOnly
	# The build for frontend-base sites is the same code with the platform adapter
	# swapped. Each build leaves out the files that only the other one can load: a
	# new file that imports either platform directly must be added to an rm below.
	rm -f ./dist/setupTest.*
	cp -r ./dist ./dist-frontend-base
	cp ./dist/platform/frontend-base.js ./dist-frontend-base/platform/index.js
	cp ./dist/platform/frontend-base.d.ts ./dist-frontend-base/platform/index.d.ts
	rm -rf ./dist/frontend-base ./dist/platform/frontend-base.*
	rm -f ./dist-frontend-base/index.* ./dist-frontend-base/AIUnitSidebarPanel.* ./dist-frontend-base/platform/frontend-platform.*
	cp ./LICENSE ./dist/LICENSE 2>/dev/null || cp ../LICENSE ./dist/LICENSE 2>/dev/null || true
	cp ./README.md ./dist/README.md

.PHONY: validate
validate:
	npm run lint -- --max-warnings 0
	npm run types
	npm test
	make build

.PHONY: validate.ci
validate.ci:
	npm ci
	make validate
