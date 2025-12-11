//@flow
import React from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { Dropdown, Flag } from 'semantic-ui-react';
import { useTranslators } from 'lib/lioness';
import storageService from 'lib/storageService';
import languageConfig from 'i18n/languageConfig';
import { setLanguageCode } from 'rootReducer';

type Props = {
  compact: boolean,
};

const LanguageChooser = ({ compact = false }: Props) => {
  const dispatch = useDispatch();
  const languageCode = useSelector(state => state.app.languageCode);
  const language = languageConfig.find(l => l.languageCode === languageCode);
  const { t } = useTranslators();
  const onChangeLanguage = (languageCode: string) => {
    storageService.set('language', languageCode);
    dispatch(setLanguageCode(languageCode));
  };

  return (
    <Dropdown text={language ? t(language.name) : ''} item>
      <Dropdown.Menu>
        {languageConfig.map(lang => (
          <Dropdown.Item
            onClick={() => onChangeLanguage(lang.languageCode)}
            key={lang.languageCode}
          >
            <Flag name={lang.flag} /> {t(lang.name)}
          </Dropdown.Item>
        ))}
      </Dropdown.Menu>
    </Dropdown>
  );
};

export default LanguageChooser;
