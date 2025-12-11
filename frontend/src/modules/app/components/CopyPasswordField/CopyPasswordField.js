import React from 'react';
import { Button, Icon, Popup } from 'semantic-ui-react';

const CopyPasswordField = ({ password, codeStyle = {}, buttonStyle = {} }) => {
  const copyToClipboard = () => {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(password);
    }
  };

  return (
    <div style={{ display: 'inline-flex', alignItems: 'center' }}>
      <code style={codeStyle}>{password}</code>
      {navigator.clipboard && (
        <Popup
          content="Copy to clipboard"
          trigger={
            <Button style={{ marginLeft: 8, ...buttonStyle }} icon onClick={copyToClipboard}>
              <Icon name="copy outline" />
            </Button>
          }
        />
      )}
    </div>
  );
};

export default CopyPasswordField;
