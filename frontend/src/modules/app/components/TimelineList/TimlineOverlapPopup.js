import { ReactElement, useState } from 'react';
import './styles.css';

type Props = {
  disabled: boolean,
  content: string,
  children: ReactElement,
};

const Popup = (props: Props) => {
  const { disabled, content, children } = props;
  const [visible, setVisible] = useState(false);

  return (
    <div
      className="popupContainer"
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
    >
      {children}
      {visible && (
        <div
          className="popup"
          style={{
            display: disabled ? 'none' : 'flex',
          }}
        >
          {content}
        </div>
      )}
    </div>
  );
};

export default Popup;
