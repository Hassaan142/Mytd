const compileMessages = async () => {
  const fs = require('fs');
  const path = require('path');
  const { po } = await import('gettext-parser');
  const languages = require('./src/i18n/languageConfig');
  const translationsDir = `${__dirname}/src/i18n/`;

  const locales = languages.map((language) => ({ locale: language.languageCode }));
  const messages = {};

  locales.forEach(({ locale, file = null }) => {
    const fileName = file || `${locale}.po`;
    const translationsFilePath = path.join(translationsDir, fileName);
    const translationsContent = fs.readFileSync(translationsFilePath);

    messages[locale] = po.parse(translationsContent);
  });

  fs.writeFileSync(
    path.join(translationsDir, 'messages.json'),
    JSON.stringify(messages, null, '  ')
  );
};

compileMessages();
